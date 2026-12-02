"""Orkestrasi chatbot retargeting: prompt sales -> agent (LangChain create_agent) -> tool cari_customer
(filter -> SQL -> skor urgensi) -> penjelasan.

Memori chat SEMENTARA di RAM server (hilang saat server mati / user reset):
- memory   : 1 percakapan terakhir + filter terakhir, dikirim ke LLM sebagai konteks
- display  : riwayat tampilan UI (termasuk baris tabel), untuk dibuka ulang di frontend
"""
import json
import re
import threading
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from ai.llm import get_llm, is_retryable, model_names
from ai.tools.filter_to_sql import RetargetingFilter, valid_values
from ai.tools.repurchase import REFERENCE_DATE, search_customers, summarize_for_llm

PROMPT_PATH = Path(__file__).parent / "prompts" / "repurchase_filter.md"


class TempMemory:
    """Riwayat per session_id di RAM, maksimal `max_items` item terakhir."""

    def __init__(self, max_items: int):
        self.max_items = max_items
        self._store: dict[str, list[dict]] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str) -> list[dict]:
        with self._lock:
            return list(self._store.get(session_id, []))

    def add(self, session_id: str, item: dict):
        with self._lock:
            items = self._store.setdefault(session_id, [])
            items.append(item)
            del items[:-self.max_items]

    def clear(self, session_id: str):
        with self._lock:
            self._store.pop(session_id, None)


class RetargetingAgent:
    def __init__(self, max_turns: int = 1, max_display: int = 30):
        self.memory = TempMemory(max_turns)      # konteks LLM
        self.display = TempMemory(max_display)   # riwayat tampilan UI

    def clear_history(self, session_id: str):
        self.memory.clear(session_id)
        self.display.clear(session_id)

    def get_display(self, session_id: str) -> list[dict]:
        return self.display.get(session_id)

    def _system_prompt(self, last_filter: str | None) -> str:
        return PROMPT_PATH.read_text(encoding="utf-8").format(
            today=REFERENCE_DATE.isoformat(),
            valid=json.dumps(valid_values(), ensure_ascii=False),
            last_filter=last_filter or "(belum ada)",
        )

    def _run_agent(self, tool, system_prompt: str, messages: list):
        """Jalankan agent, pindah ke model cadangan bila kena kuota/server penuh."""
        last_err = None
        for name in model_names():
            try:
                agent = create_agent(model=get_llm(name), tools=[tool], system_prompt=system_prompt)
                return agent.invoke({"messages": messages}, config={"recursion_limit": 6})
            except Exception as e:
                last_err = e
                print(f"[Agent] model {name} gagal: {str(e)[:150]}")
                if not is_retryable(e):
                    raise
        raise last_err

    def ask(self, question: str, session_id: str = "default") -> dict:
        """Return {answer, filter (RetargetingFilter|None), total, rows (DataFrame|None)}."""
        state = {"filter": None, "total": 0, "rows": None}  # diisi tool, dibaca setelah agent selesai

        def cari_customer(**kwargs) -> str:
            f = RetargetingFilter(**kwargs)
            rows, total = search_customers(f)
            state.update(filter=f, total=total, rows=rows)
            return json.dumps(summarize_for_llm(rows, total), ensure_ascii=False, default=str)

        tool = StructuredTool.from_function(
            func=cari_customer,
            name="cari_customer",
            description="Cari customer untuk retargeting berdasarkan filter. Hasil diurutkan skor urgensi.",
            args_schema=RetargetingFilter,
        )

        prev = self.memory.get(session_id)
        last_filter = next((t["filter"] for t in reversed(prev) if t.get("filter")), None)
        messages = []
        for t in prev:
            messages += [HumanMessage(content=t["user"]), AIMessage(content=t["assistant"])]
        messages.append(HumanMessage(content=question))

        result = self._run_agent(tool, self._system_prompt(last_filter), messages)

        content = result["messages"][-1].content
        answer = (content[0].get("text", "") if isinstance(content, list) else content).strip()
        answer = re.sub(r"\s*\[filter:.*?\]\s*$", "", answer, flags=re.S).strip()  # jaga-jaga LLM menyalin catatan internal

        # filter disimpan terpisah (masuk system prompt, bukan teks jawaban)
        new_filter = state["filter"].model_dump_json(exclude_defaults=True) if state["filter"] else last_filter
        self.memory.add(session_id, {"user": question, "assistant": answer, "filter": new_filter})
        rows = state["rows"]
        self.display.add(session_id, {
            "user": question, "answer": answer,
            "rows": [] if rows is None else rows.to_dict(orient="records"),
        })
        return {"answer": answer, **state}


retargeting_agent = RetargetingAgent()
