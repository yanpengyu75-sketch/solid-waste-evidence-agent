import pathlib
import sys


def main() -> int:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
    from solid_waste_lci_agent.llm_client import LLMClient

    client = LLMClient()
    print(
        "available:",
        client.available,
        "mode:",
        client.mode,
        "model:",
        client.model,
    )
    if not client.available:
        raise SystemExit("No API or Codex CLI authentication is available")
    print(
        client.chat_json(
            "Extract explicitly reported fields. Return the requested JSON schema.",
            "Wet mass: 100 kg. Moisture: 5%.",
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
