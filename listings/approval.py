from desk.access import ALICE, Denied
from desk.scenario import FIELDS, sandbox
from desk.storage import edit


if __name__ == "__main__":
    with sandbox() as lab:
        lab.seed("A71")
        edit(lab.db, ALICE, "draft-A71",
             dict(FIELDS, summary="Different request"))
        try:
            lab.send("A71")
        except Denied as error:
            print(error)
        print("tickets:", lab.provider.count())
