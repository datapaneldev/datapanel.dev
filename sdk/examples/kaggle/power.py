"""Household electricity: past 7 days -> next 24 hours with a GRU, split by date."""
import pandas as pd

table, splits = load()
load_kw = table["global_active_power"].to_numpy().astype("float32")
hour = pd.to_datetime(table["hour"].to_pandas())  # datasets keep times as text
clock = np.stack([f(2 * np.pi * v / n) for v, n in ((hour.dt.hour, 24), (hour.dt.dayofweek, 7), (hour.dt.dayofyear, 365.25))
                  for f in (np.sin, np.cos)], 1).astype("float32")
other = np.stack([table[c].to_numpy() for c in ("voltage", "sub_metering_1", "sub_metering_2", "sub_metering_3")], 1).astype("float32")
fit_rows = splits["train"]
mean, std = load_kw[fit_rows].mean(), load_kw[fit_rows].std()
other = (other - other[fit_rows].mean(0)) / other[fit_rows].std(0)
series = torch.tensor(np.column_stack([(load_kw - mean) / std, other, clock]))
PAST, AHEAD = 168, 24
missing = np.concatenate([[0], np.cumsum(table["missing"].to_numpy())])


def windows(rows, step):
    """First forecast hours whose whole 24-hour target lies in the split and was really measured."""
    start = np.arange(max(PAST, rows[0]), rows[-1] - AHEAD + 2, step)
    return start[missing[start + AHEAD] == missing[start]]


names = ("train", "val", "test")
starts = [windows(splits[n], s) for n, s in zip(names, (2, 6, 1))]
where = torch.tensor(np.concatenate(starts))
edge = np.cumsum([0] + [len(s) for s in starts])
parts = {n: np.arange(edge[i], edge[i + 1]) for i, n in enumerate(names)}
target = series[:, 0][where[:, None] + torch.arange(AHEAD)]


class Forecaster(nn.Module):
    def __init__(self, width=64):
        super().__init__()
        self.gru = nn.GRU(series.shape[1], width, batch_first=True)
        self.head = nn.Sequential(nn.Linear(width + 6 + 3, 64), nn.ReLU(), nn.Dropout(0.1), nn.Linear(64, 1))

    def forward(self, at):
        past = series[at[:, None] - PAST + torch.arange(PAST)]
        memory = self.gru(past)[1][-1]
        ahead = at[:, None] + torch.arange(AHEAD)
        # Known before the forecast: the calendar, same hour yesterday / last week, last value.
        known = torch.cat([series[ahead][:, :, 5:], series[ahead - 24][:, :, :1], series[ahead - 168][:, :, :1],
                           past[:, -1:, :1].expand(-1, AHEAD, -1)], 2)
        return self.head(torch.cat([memory[:, None].expand(-1, AHEAD, -1), known], 2))[:, :, 0]


net = Forecaster()
history = fit(net, [where], target, parts, nn.HuberLoss(), lambda p, t: -(p - t).abs().mean() * std, epochs=8, lr=4e-3)
at, truth = where[parts["test"]], target[parts["test"]]


def errors(p):
    return {"mae_kw": float((p - truth).abs().mean() * std), "rmse_kw": float(((p - truth) ** 2).mean().sqrt() * std)}


finish("power", net, history, errors(predict(net, [where], parts["test"])),
       {"same_hour_yesterday": errors(series[:, 0][at[:, None] - 24 + torch.arange(AHEAD)]),
        "same_hour_last_week": errors(series[:, 0][at[:, None] - 168 + torch.arange(AHEAD)])},
       test_period=[str(hour[splits["test"][0]]), str(hour[splits["test"][-1]])])
