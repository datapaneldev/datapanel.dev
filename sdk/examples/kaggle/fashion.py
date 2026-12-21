"""Clothing photos -> 10 classes with a small CNN. Baseline: multinomial logistic regression."""
table, splits = load()
x = torch.tensor(binary(table, "image", (1, 28, 28)).copy()).float().div_(255).sub_(0.286).div_(0.353)
y = torch.tensor(table["label"].to_numpy().astype("int64"))


def block(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))


net = nn.Sequential(block(1, 16), block(16, 32), block(32, 64), nn.Flatten(), nn.Dropout(0.2),
                    nn.Linear(64 * 9, 10))
history = fit(net, [x], y, splits, nn.CrossEntropyLoss(label_smoothing=0.05), accuracy, epochs=5, lr=8e-3)
linear = nn.Sequential(nn.Flatten(), nn.Linear(784, 10))
fit(linear, [x], y, splits, nn.CrossEntropyLoss(), accuracy, epochs=3, budget=400)
test = splits["test"]
finish("fashion", net, history, {"accuracy": accuracy(predict(net, [x], test), y[test])},
       {"logistic_regression_accuracy": accuracy(predict(linear, [x], test), y[test])})
