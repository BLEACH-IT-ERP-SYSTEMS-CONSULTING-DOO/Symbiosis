"""Optional offline integration check. Uses already installed models and synthetic inputs."""

import argparse
import os
import socket
from tempfile import TemporaryDirectory

from symbiosis.conversations import Conversations
from symbiosis.ollama import Ollama
from symbiosis.workspace import Workspace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="llama3.2:3b")
    parser.add_argument("--embedding", default="nomic-embed-text:latest")
    args = parser.parse_args()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        os.environ["SYMBIOSIS_OLLAMA_PORT"] = str(s.getsockname()[1])
    client = Ollama()
    try:
        available = client.start()
        print("Local Ollama models:", len(available["models"]), flush=True)
        print("Capabilities:", sorted(client.capabilities("local", args.model)), flush=True)
        with TemporaryDirectory() as directory:
            chats = Conversations(Workspace(directory), client)
            key = chats.new("local")["current"]["id"]
            docs = chats.upload(key, "erp.csv", b"MATNR,MEINS\n000823,KG\n")
            payload = dict(
                id=key,
                provider="local",
                model=args.model,
                documents=[docs["documents"][0]["id"]],
                question="What is the MEINS code for material 000823? Give the code only.",
                embedding=args.embedding,
            )
            for part in chats.ask(payload):
                if part.get("done"):
                    print("Completed", part)
            response = chats.state(key)["turns"][-1]["answer"]
            assert "KG" in response.upper(), "Unexpected response"
            print("Verified the expected UOM.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
