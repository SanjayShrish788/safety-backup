"""Persistent vector memory using ChromaDB."""
import time
import pathlib
import chromadb

DB_PATH = pathlib.Path(__file__).resolve().parent.parent.parent / "aida_data" / "memory_db"

class MemoryCore:
    def __init__(self):
        DB_PATH.mkdir(parents=True, exist_ok=True)
        try:
            self.client = chromadb.PersistentClient(path=str(DB_PATH))
            self.collection = self.client.get_or_create_collection(
                name="aida_core_memory",
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            print(f"[Memory] Failed to init ChromaDB: {e}")
            self.client = None
            self.collection = None

    def store(self, user_query: str, agent_action: str):
        if not self.collection:
            return
        
        doc = f"User request: {user_query} | AIDA Outcome: {agent_action}"
        try:
            count = self.collection.count()
            self.collection.add(
                documents=[doc],
                metadatas=[{"type": "task_log", "timestamp": str(time.time())}],
                ids=[f"mem_{count}_{int(time.time())}"]
            )
        except Exception as e:
            print(f"[Memory] Store failed: {e}")

    def recall(self, query: str, n_results: int = 3) -> str:
        if not self.collection:
            return ""
            
        try:
            if self.collection.count() == 0:
                return ""
                
            res = self.collection.query(query_texts=[query], n_results=n_results)
            docs = res.get('documents', [])
            if docs and docs[0]:
                formatted = "\n".join([f"- {d}" for d in docs[0]])
                return f"Relevant Past Memories:\n{formatted}"
            return ""
        except Exception as e:
            print(f"[Memory] Recall failed: {e}")
            return ""

_memory_instance = None

def get_memory() -> MemoryCore:
    global _memory_instance
    if _memory_instance is None:
        _memory_instance = MemoryCore()
    return _memory_instance
