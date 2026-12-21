"""Will a customer subscribe? Category embeddings + MLP, compared with LightGBM.
Call duration is not in the table: it is only known after the call and would leak the answer."""
import lightgbm as lgb
from pandas.api.types import is_numeric_dtype

table, splits = load()
frame = table.to_pandas()
y = torch.tensor(frame["y"].to_numpy().astype("float32"))
features = frame.drop(columns=["y", "split", "__dp_row"], errors="ignore")
words = [c for c in features if not is_numeric_dtype(features[c])]
numbers = [c for c in features if c not in words]
levels = {c: {v: i for i, v in enumerate(sorted(features[c].unique()))} for c in words}
codes = np.stack([features[c].map(levels[c]) for c in words], 1).astype("int64")
values = features[numbers].to_numpy("float32")
squash = np.sign(values) * np.log1p(np.abs(values))
rows = splits["train"]
squash = (squash - squash[rows].mean(0)) / squash[rows].std(0)
inputs = [torch.tensor(codes), torch.tensor(squash.astype("float32"))]


class Tabular(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.ModuleList(nn.Embedding(len(levels[c]), min(8, len(levels[c]))) for c in words)
        width = sum(e.embedding_dim for e in self.embed) + len(numbers)
        self.net = nn.Sequential(nn.Linear(width, 96), nn.ReLU(), nn.Dropout(0.3), nn.Linear(96, 48), nn.ReLU(),
                                 nn.Dropout(0.2), nn.Linear(48, 1))

    def forward(self, codes, values):
        return self.net(torch.cat([e(codes[:, i]) for i, e in enumerate(self.embed)] + [values], 1))[:, 0]


net = Tabular()
history = fit(net, inputs, y, splits, nn.BCEWithLogitsLoss(), auc, epochs=20, batch=256, lr=3e-3)
both, truth = np.column_stack([codes, values]), y.numpy()
part = lambda s, **k: lgb.Dataset(both[splits[s]], truth[splits[s]], categorical_feature=list(range(len(words))), **k)
train = part("train")
tree = lgb.train({"objective": "binary", "metric": "auc", "learning_rate": 0.04, "num_leaves": 31, "num_threads": 2,
                  "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1, "min_data_in_leaf": 60,
                  "seed": 0, "verbose": -1},
                 train, 800, [part("val", reference=train)], callbacks=[lgb.early_stopping(50, verbose=False)])
test = splits["test"]
score = predict(net, inputs, test).numpy()
top = np.argsort(-score)[:len(score) // 10]
finish("bank", net, history, {"auc": auc(score, truth[test]), "top_10_percent_hit_rate": truth[test][top].mean()},
       {"lightgbm_auc": auc(tree.predict(both[test]), truth[test]), "average_hit_rate": truth[test].mean()},
       save={"levels": levels, "numbers": numbers})
