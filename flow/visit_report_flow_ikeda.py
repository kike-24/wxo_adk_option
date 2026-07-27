from typing import List

from pydantic import BaseModel, Field
from ibm_watsonx_orchestrate.flow_builder.flows import Flow, flow, START, END, Branch


# ---------------------------------------------------------------------------
# 入出力スキーマ
# ---------------------------------------------------------------------------

class FlowInput(BaseModel):
    """フローへの入力。調査対象の企業ティッカーシンボルのリストを受け取ります。"""
    companies: list[str] = Field(
        description="調査対象の企業ティッカーシンボルのリスト。例：['IBM', 'JPM', 'MSFT']"
    )


class CompanyRecord(BaseModel):
    """Foreach ノードが1反復ごとに処理するアイテムのスキーマ。"""
    company: str = Field(description="企業のティッカーシンボル")


class AgentOutput(BaseModel):
    """finance_agent_ikeda から受け取る出力スキーマ。"""
    sector: str = Field(description="企業の業種（例：Technology, Financial Services）")
    summary: str = Field(
        description="財務情報と提案ポイントをまとめたテキスト（300字以内の箇条書き）"
    )


class CompanyReport(BaseModel):
    """1社分の調査レポート。"""
    company: str = Field(description="企業のティッカーシンボル")
    sector: str = Field(description="企業の業種")
    summary: str = Field(description="財務情報と提案ポイントをまとめたテキスト")


class FlowOutput(BaseModel):
    """フロー全体の出力。各企業の調査レポートリストを返します。"""
    reports: List[CompanyReport] = Field(
        description="企業ごとの訪問前調査レポートのリスト",
        default_factory=list,
    )


# ---------------------------------------------------------------------------
# フロー定義
# ---------------------------------------------------------------------------

@flow(
    name="visit_report_flow_ikeda",
    display_name="訪問前調査レポート一括生成_ikeda",
    description="企業リストを入力すると、各企業の財務情報と提案ポイントを含む訪問前調査レポートを一括生成します。",
    input_schema=FlowInput,
    output_schema=FlowOutput,  # チャット UI に結果を返すために必須
    # suppress_agent_summarization=False は ADK v2.13.0 以降で使用可能
    # pip install --upgrade ibm-watsonx-orchestrate==2.13.0 でアップグレード後に有効化できます
)
def build_visit_report_flow(aflow: Flow = None) -> Flow:
    """企業リストを Foreach で反復し、各社の調査レポートを生成するフロー。"""

    # Foreach ノード — 企業リストを1社ずつ処理
    foreach_flow: Flow = aflow.foreach(item_schema=CompanyRecord)

    # Agent ノード（Foreach 内）
    # finance_agent_ikeda を呼び出し、財務情報と業種・提案ポイントを取得する
    # {parent._current_item.company} で Foreach の現在アイテムのティッカーシンボルをメッセージに埋め込む
    # 回答を箇条書き・300字以内と指定することで LLM の生成時間を短縮する
    research_node = foreach_flow.agent(
        name="research_agent_node",
        agent="finance_agent_ikeda",
        display_name="企業調査",
        description="finance_agent_ikeda を使って企業の財務情報と提案ポイントを調査します。",
        message=(
            "ティッカーシンボル「{parent._current_item.company}」について以下を調べてください。\n"
            "・業種（sector）\n"
            "・直近の売上・利益などの財務ハイライト（2〜3点）\n"
            "・営業訪問前に押さえるべき提案ポイント（2〜3点）\n"
            "回答は簡潔な箇条書きで、300字以内の日本語でまとめてください。"
        ),
        output_schema=AgentOutput,
    )

    # Foreach 内のエッジ定義
    foreach_flow.sequence(START, research_node, END)

    # メインフローのエッジ定義
    aflow.sequence(START, foreach_flow, END)

    return aflow
