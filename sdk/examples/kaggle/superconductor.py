"""Critical temperature of superconductors from 81 material features. The same formula never appears
in two splits. Baselines: linear regression and LightGBM."""
import lightgbm as lgb

table, splits = load()
skip = {"critical_temp", "material", "split", "__dp_row"}
names = [c for c in table.column_names if c not in skip]
raw = np.stack([table[c].to_numpy() for c in names], 1).astype("float32")
kelvin = table["critical_temp"].to_numpy().astype("float32")
rows = splits["train"]
x = ((raw - raw[rows].mean(0)) / (raw[rows].std(0) + 1e-6)).clip(-6, 6)
scale = np.log1p(kelvin)
mean, std = scale[rows].mean(), scale[rows].std()
y = torch.tensor((scale - mean) / std)


class Residual(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.net = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, width), nn.GELU(), nn.Dropout(0.15),
                                 nn.Linear(width, width))

    def forward(self, z):
        return z + self.net(z)


net = nn.Sequential(nn.Linear(len(names), 192), Residual(192), Residual(192), Residual(192), nn.GELU(),
                    nn.Linear(192, 1), nn.Flatten(0))
to_kelvin = lambda p: np.expm1(np.asarray(p) * std + mean)
inputs = [torch.tensor(x)]


def report(p, rows):
    error = p - kelvin[rows]
    return {"rmse_k": float(np.sqrt((error ** 2).mean())), "mae_k": float(np.abs(error).mean()),
            "r2": float(1 - (error ** 2).sum() / ((kelvin[rows] - kelvin[rows].mean()) ** 2).sum())}


history = fit(net, inputs, y, splits, nn.HuberLoss(),
              lambda p, t: -np.sqrt(((to_kelvin(p) - to_kelvin(t)) ** 2).mean()), epochs=60, batch=128, lr=2e-3, decay=1e-3)
test = splits["test"]
line = np.linalg.lstsq(np.column_stack([x, np.ones(len(x))])[rows], kelvin[rows], rcond=None)[0]
train = lgb.Dataset(raw[rows], kelvin[rows])
tree = lgb.train({"objective": "l2", "learning_rate": 0.04, "num_leaves": 63, "feature_fraction": 0.4, "bagging_fraction": 0.8,
                  "bagging_freq": 1, "num_threads": 2, "seed": 0, "verbose": -1}, train, 1000,
                 [lgb.Dataset(raw[splits["val"]], kelvin[splits["val"]], reference=train)],
                 callbacks=[lgb.early_stopping(50, verbose=False)])
finish("superconductor", net, history, report(to_kelvin(predict(net, inputs, test)), test),
       {"linear_regression": report(np.column_stack([x, np.ones(len(x))])[test] @ line, test),
        "lightgbm": report(tree.predict(raw[test]), test)},
       save={"features": names})
