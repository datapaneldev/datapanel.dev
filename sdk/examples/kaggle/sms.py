"""Spam or not: word embeddings + 1-D CNN on text messages. Baseline: TF-IDF + logistic regression."""
import re
from collections import Counter

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

table, splits = load()
text = table["text"].to_pylist()
y = torch.tensor(table["label"].to_numpy().astype("float32"))
words = [re.findall(r"<[a-z]+>|[a-z']+|\d+|[!?£$]", t.lower()) for t in text]
count = Counter(w for i in splits["train"] for w in words[i])  # vocabulary from training rows only
vocabulary = {w: i + 2 for i, (w, n) in enumerate(count.most_common(6000)) if n > 1}
LENGTH = 48
x = torch.zeros(len(text), LENGTH, dtype=torch.long)
for i, w in enumerate(words):
    ids = [vocabulary.get(v, 1) for v in w[:LENGTH]]
    x[i, :len(ids)] = torch.tensor(ids, dtype=torch.long)


class TextCNN(nn.Module):
    def __init__(self, width=48):
        super().__init__()
        self.embed = nn.Embedding(len(vocabulary) + 2, width, padding_idx=0)
        self.convs = nn.ModuleList(nn.Conv1d(width, 48, k, padding=k // 2) for k in (1, 3, 5))
        self.head = nn.Sequential(nn.Dropout(0.5), nn.Linear(144, 1))

    def forward(self, ids):
        z = self.embed(ids).transpose(1, 2)
        return self.head(torch.cat([c(z).relu().amax(2) for c in self.convs], 1))[:, 0]


def report(score, threshold, truth):
    p, t = np.asarray(score) > threshold, np.asarray(truth) == 1
    hit = (p & t).sum()
    return {"f1": 2 * hit / (p.sum() + t.sum()), "precision": hit / max(1, p.sum()), "recall": hit / t.sum(),
            "accuracy": (p == t).mean()}


net = TextCNN()
history = fit(net, [x], y, splits, nn.BCEWithLogitsLoss(), lambda p, t: report(p, 0, t)["f1"], epochs=12,
              batch=64, lr=3e-3)
tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=2)
known = [text[i] for i in splits["train"]]
linear = LogisticRegression(C=30, max_iter=1000).fit(tfidf.fit_transform(known), y[splits["train"]].numpy())
test = splits["test"]
finish("sms", net, history, report(predict(net, [x], test), 0, y[test]),
       {"tfidf_logistic_regression": report(linear.decision_function(tfidf.transform([text[i] for i in test])), 0, y[test])},
       save={"vocabulary": vocabulary})
