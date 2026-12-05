from desk.access import ALICE
from desk.decisions import decision
from desk.graph import build_graph, initial_state
from desk.observability import langfuse_callbacks


def run(device="mac", choose=decision, subject=ALICE,
        symptom="connection drops after wake"):
    app = build_graph(choose, subject)
    final = app.invoke(initial_state(device, symptom),
                       config={"callbacks": langfuse_callbacks()})
    return final["result"]


if __name__ == "__main__":
    print(run("mac"))
    print(run("linux"))
