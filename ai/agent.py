"""Orkestrasi chatbot retargeting: prompt sales -> agent (LangChain create_agent) -> tool cari_customer
(filter -> SQL -> skor urgensi) -> penjelasan.

Agent tidak menyimpan state. Konteks percakapan sebelumnya (`prev`) dibaca pemanggil dari tabel
chat_history dan dikirim ke `ask()`; hasilnya disimpan lagi oleh pemanggil (backend/routers/chat.py).
"""
import json
import re
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from ai.llm import get_llm, is_retryable, model_names
from ai.tools.filter_to_sql import RetargetingFilter, valid_values
from ai.tools.repurchase import REFERENCE_DATE, search_customers, summarize_for_llm

PROMPT_PATH = Path(__file__).parent / "prompts" / "repurchase_filter.md"


class RetargetingAgent:
    def _system_prompt(self, last_filter: dict | None) -> str:
        return PROMPT_PATH.read_text(encoding="utf-8").format(
            today=REFERENCE_DATE.isoformat(),
            valid=json.dumps(valid_values(), ensure_ascii=False),
            last_filter=json.dumps(last_filter, ensure_ascii=False) if last_filter else "(belum ada)",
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

    def ask(self, question: str, prev: dict | None = None) -> dict:
        """prev = {question, answer, filter} percakapan terakhir (boleh None).
        Return {answer, filter (RetargetingFilter|None), total, rows (DataFrame|None)}."""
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

        messages = []
        if prev:
            messages += [HumanMessage(content=prev["question"]), AIMessage(content=prev["answer"])]
        messages.append(HumanMessage(content=question))

        result = self._run_agent(tool, self._system_prompt(prev.get("filter") if prev else None), messages)

        content = result["messages"][-1].content
        answer = (content[0].get("text", "") if isinstance(content, list) else content).strip()
        answer = re.sub(r"\s*\[filter:.*?\]\s*$", "", answer, flags=re.S).strip()  # jaga-jaga LLM menyalin catatan internal
        return {"answer": answer, **state}


retargeting_agent = RetargetingAgent()
