from desk.scenario import sandbox


if __name__ == "__main__":
    with sandbox() as lab:
        lab.seed("A71")
        try:
            lab.send("A71", lose_reply=True)
        except TimeoutError:
            print("pending: receipt unknown")
        lab.restart()
        print("receipt:", lab.send("A71"))
        print("tickets:", lab.provider.count())
