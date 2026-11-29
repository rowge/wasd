// Open one Qt 6 QML file. Bazzite has the Qt libraries and not the qml tool.
#include <QByteArray>
#include <QFile>
#include <QFileInfo>
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QUrl>
#include <QVariant>

static bool wasdHardcore()
{
    const QString path = QStringLiteral("/usr/share/wasd/channel");
    const QFileInfo info(path);
    if (!info.exists() || info.isSymLink() || !info.isFile())
        return false;
    QFile channel(path);
    if (!channel.open(QIODevice::ReadOnly))
        return false;
    const QByteArray text = channel.read(32).trimmed();
    return text == "hardcore";
}

int main(int argc, char *argv[])
{
    QGuiApplication app(argc, argv);
    if (argc < 2)
        return 2;
    QQmlApplicationEngine engine;
    engine.rootContext()->setContextProperty(QStringLiteral("WasdHardcore"), QVariant(wasdHardcore()));
    engine.load(QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
    if (engine.rootObjects().isEmpty())
        return 1;
    return app.exec();
}
