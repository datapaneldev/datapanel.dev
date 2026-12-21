"""Microscope images of blood cells -> 8 cell types with a colour CNN. Not for clinical use."""
table, splits = load()
x = torch.tensor(binary(table, "image", (28, 28, 3)).copy()).permute(0, 3, 1, 2).float().div_(255).sub_(0.7).div_(0.2)
y = torch.tensor(table["label"].to_numpy().astype("int64"))


def block(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(2))


def flips(values, wanted):  # cells have no preferred orientation
    image = values[0]
    if torch.rand(()) < 0.5:
        image = image.flip(3)
    return [torch.rot90(image, int(torch.randint(4, ())), (2, 3))], wanted


net = nn.Sequential(block(3, 32), block(32, 64), block(64, 96), nn.Flatten(), nn.Dropout(0.3),
                    nn.Linear(96 * 9, 8))
history = fit(net, [x], y, splits, nn.CrossEntropyLoss(label_smoothing=0.05), accuracy, epochs=15,
              lr=6e-3, augment=flips)
colour = torch.cat([x.mean((2, 3)), x.std((2, 3))], 1)  # what colour alone can tell
linear = nn.Linear(6, 8)
fit(linear, [colour], y, splits, nn.CrossEntropyLoss(), accuracy, epochs=20, lr=3e-2, budget=400)
test = splits["test"]
out = predict(net, [x], test)
finish("blood", net, history,
       {"accuracy": accuracy(out, y[test]), "macro_f1": macro_f1(out.argmax(1).numpy(), y[test].numpy(), 8)[0]},
       {"mean_colour_linear_accuracy": accuracy(predict(linear, [colour], test), y[test])})
