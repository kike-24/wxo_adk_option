# フローを作ってみよう！

これまでの Lab では、`finance_agent` にツールとナレッジベースを組み込み、1社ずつ対話的に調査できるエージェントを作りました。しかし営業の現場では「担当企業リストを一括で調べたい」「業種に応じて提案観点を自動で切り替えたい」といったニーズがあります。

このLabでは、**Agentic Workflow（フロー）** を使って `finance_agent` をノードとして組み込み、複数企業の訪問前調査レポートを自動生成するフローを構築します。完成後は新しく作成する `report_agent` からこのフローを呼び出します。

| ノード | 役割 |
|--------|------|
| **Foreach Node** | 企業リストを1社ずつ反復処理する |
| **Agent Node** | `finance_agent` を呼び出して財務情報と提案ポイントを取得する |
| **Branch Node** | 取得した業種（sector）で処理を分岐する（オプション） |
| **Prompt Node** | 業種別の観点でレポートを整形する（オプション） |

!!! note
    このLabは **ナレッジ Lab** が完了していることを前提とします。ナレッジベース付きの `finance_agent_<イニシャル>` が構築済みの状態から始めてください。

## フローとは

Agentic Workflow（フロー）は、エージェントやツール、LLMなどの処理をノードとして組み合わせ、複雑な業務ロジックを自動実行する仕組みです。フローは**ツールとしてインポート**し、エージェントに紐付けて使います。

エージェントが「何を話すか」を担うのに対し、フローは「どの順番で何を実行するか」を担います。

## 環境のactivate

1. SaaS環境がactivateされていることを確認します。
    ```
    orchestrate env list
    ```
    対象のSaaS環境に `*`（アスタリスク）が付いていれば準備完了です。まだの場合は以下のコマンドでactivateしてください。
    ```
    orchestrate env activate <your-env-name>
    ```

## フローの作成

### Step 1：最小構成（Foreach + Agent Node）

まず、企業リストを反復しながら `finance_agent` を呼び出す最小構成のフローを作成します。

!!! tip "処理時間について"
    このフローは Foreach 内で `finance_agent` が yfinance ツールを呼び出し、LLM が回答を生成するため、**企業1社あたり15〜30秒程度**かかります。まずは**1社**で動作確認してから、複数社に増やすことをおすすめします。

1. `flow` フォルダを必要に応じて作成し、以下の内容で `visit_report_flow_<イニシャル>.py` を作成します。

    ``` python title="visit_report_flow_<イニシャル>.py"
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
        """finance_agent_<イニシャル> から受け取る出力スキーマ。"""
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
        name="visit_report_flow_<イニシャル>",
        display_name="訪問前調査レポート一括生成_<イニシャル>",
        description="企業リストを入力すると、各企業の財務情報と提案ポイントを含む訪問前調査レポートを一括生成します。",
        input_schema=FlowInput,
        output_schema=FlowOutput,  # チャット UI に結果を返すために必須
        # suppress_agent_summarization=False は ADK v2.13.0 以降で使用可能
    )
    def build_visit_report_flow(aflow: Flow = None) -> Flow:
        """企業リストを Foreach で反復し、各社の調査レポートを生成するフロー。"""

        # Foreach ノード — 企業リストを1社ずつ処理
        foreach_flow: Flow = aflow.foreach(item_schema=CompanyRecord)

        # Agent ノード（Foreach 内）
        # finance_agent_<イニシャル> を呼び出し、財務情報と業種・提案ポイントを取得する
        # {parent._current_item.company} で Foreach の現在アイテムのティッカーシンボルをメッセージに埋め込む
        research_node = foreach_flow.agent(
            name="research_agent_node",
            agent="finance_agent_<イニシャル>",
            display_name="企業調査",
            description="finance_agent_<イニシャル> を使って企業の財務情報と提案ポイントを調査します。",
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
    ```

    !!! note
        - `@flow` デコレータでフローの名前・説明・入出力スキーマを定義します。
        - **`output_schema`** にフロー全体の出力型を指定します。これがないとフロー完了後もプレビューチャットがローディングのまま止まるため、必ず指定してください。
        - **`suppress_agent_summarization=False`** を指定することで、フロー完了後にエージェントが結果を自然言語で要約してチャット UI に表示します。デフォルト（`True`=スキップ）のままだと、出力がチャットに返ってこない場合があります。
        - `aflow.foreach()` で Foreach ノードを作成し、`item_schema` に1反復分のデータ構造を指定します。
        - `foreach_flow.agent()` で Foreach の内側にエージェントノードを追加します。`agent` パラメータには、インポート済みのエージェント名を文字列で指定します。
        - `message` パラメータがエージェントへの指示になります。`{parent._current_item.<フィールド名>}` の形式で、Foreach の現在アイテムの値をメッセージに埋め込めます。これを指定しないと、エージェントがどの企業を調査すべきか分からず逆質問してしまうため、必ず含めてください。
        - 回答を**箇条書き・300字以内**と指定することで LLM の生成時間を大幅に短縮できます。

2. 以下のコマンドでフローをインポートします。フローは**ツールの一種**としてインポートします。
    ```
    orchestrate tools import -k flow -f ./flow/visit_report_flow_<イニシャル>.py
    ```

    !!! note
        `-k flow` がフローのインポートを示すオプションです。フロー内で `yfinance` など外部ライブラリを使うツールが `finance_agent` 経由で呼ばれる場合、フロー自体には requirements.txt の指定は不要です。

3. インポートが完了したら、ツールの一覧を確認します。
    ```
    orchestrate tools list
    ```
    `visit_report_flow_<イニシャル>` が表示されれば成功です。

4. `agents` フォルダ配下に、以下の内容で `report_agent_<イニシャル>.yaml` を作成します。
    ``` yaml title="report_agent_<イニシャル>.yaml"
    spec_version: v1
    kind: native
    style: default
    name: report_agent_<イニシャル>
    llm: groq/openai/gpt-oss-120b
    description: >
      複数企業の訪問前調査レポートを一括生成するエージェントです。
    instructions: >
      あなたは営業担当者の訪問前調査を支援するエージェントです。
      企業名を受け取ったら、まず証券取引所で使われるティッカーシンボルに変換し、
      visit_report_flow_<イニシャル> を使って各企業の訪問前調査レポートを一括生成してください。
      回答は必ず日本語で行ってください。
    tools:
      - visit_report_flow_<イニシャル>
    welcome_content:
      welcome_message: "訪問前調査レポート一括生成エージェント"
      description: "企業リストを渡すと、各社の訪問前調査レポートを一括生成します"
    starter_prompts:
      is_default_prompts: false
      prompts:
        - id: "prompt_id_1"
          title: "1社の調査レポート（動作確認用）"
          subtitle: "IBMの訪問前調査レポートを生成します。まずここで動作を確認してください。"
          prompt: "IBMの訪問前調査レポートを作成してください。"
          state: "active"
        - id: "prompt_id_2"
          title: "3社の調査レポート"
          subtitle: "IBM・Microsoft・Visaの訪問前調査レポートを一括生成します。"
          prompt: "IBM、Microsoft、Visaの3社の訪問前調査レポートを作成してください。"
          state: "active"
    ```

5. `report_agent_<イニシャル>` をインポートします。
    ```
    orchestrate agents import -f ./agents/report_agent_<イニシャル>.yaml
    ```

6. チャットUIで `report_agent_<イニシャル>` を開き、スターター・プロンプト **「1社の調査レポート（動作確認用）」** をクリックして動作を確認します。
    IBMの調査結果が返ってくることを確認してください。

    !!! note
        **Show Reasoning** をクリックすると、Foreach ノードが1回実行され、`finance_agent` が呼ばれていることを確認できます。動作確認後、「3社の調査レポート」プロンプトで複数社処理も試してみましょう。

---

### Step 2：Branch Node と Prompt Node を追加する（オプション）

!!! info "このステップはオプションです"
    Branch Node と Prompt Node を追加することで、業種（sector）によってレポートの観点を自動的に切り替えられます。時間に余裕がある場合、または基本シナリオの動作確認が済んだ後に試してください。

業種（sector）によってレポートの観点を切り替えるために、Branch Node と Prompt Node を追加します。
`visit_report_flow_<イニシャル>.py` を以下の内容に更新してください。

``` python title="visit_report_flow_<イニシャル>.py"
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
    """finance_agent_<イニシャル> から受け取る出力スキーマ。"""
    sector: str = Field(description="企業の業種（例：Technology, Financial Services）")
    summary: str = Field(
        description="財務情報と提案ポイントをまとめたテキスト（300字以内の箇条書き）"
    )


class ReportOutput(BaseModel):
    """Prompt ノードが生成する1社分のレポート。"""
    company: str = Field(description="企業のティッカーシンボル")
    sector: str = Field(description="業種")
    report: str = Field(description="訪問前調査レポート本文")


class FlowOutput(BaseModel):
    """フロー全体の出力。各企業のレポートリストを返します。"""
    reports: List[ReportOutput] = Field(
        description="企業ごとの訪問前調査レポートのリスト",
        default_factory=list,
    )


# ---------------------------------------------------------------------------
# フロー定義
# ---------------------------------------------------------------------------

@flow(
    name="visit_report_flow_<イニシャル>",
    display_name="訪問前調査レポート一括生成【<イニシャル>】",
    description="企業リストを入力すると、各企業の財務情報と提案ポイントを含む訪問前調査レポートを一括生成します。",
    input_schema=FlowInput,
    output_schema=FlowOutput,  # チャット UI に結果を返すために必須
    # suppress_agent_summarization=False は ADK v2.13.0 以降で使用可能
)
def build_visit_report_flow(aflow: Flow = None) -> Flow:
    """企業リストを Foreach で反復し、各社の調査レポートを生成するフロー。"""

    # Foreach ノード — 企業リストを1社ずつ処理
    foreach_flow: Flow = aflow.foreach(item_schema=CompanyRecord)

    # Agent ノード（Foreach 内）
    # {parent._current_item.company} で Foreach の現在アイテムのティッカーシンボルをメッセージに埋め込む
    research_node = foreach_flow.agent(
        name="research_agent_node",
        agent="finance_agent_<イニシャル>",
        display_name="企業調査",
        description="finance_agent_<イニシャル> を使って企業の財務情報と提案ポイントを調査します。",
        message=(
            "ティッカーシンボル「{parent._current_item.company}」について以下を調べてください。\n"
            "・業種（sector）\n"
            "・直近の売上・利益などの財務ハイライト（2〜3点）\n"
            "・営業訪問前に押さえるべき提案ポイント（2〜3点）\n"
            "回答は簡潔な箇条書きで、300字以内の日本語でまとめてください。"
        ),
        output_schema=AgentOutput,
    )

    # Branch ノード（Foreach 内）
    # research_node の出力 sector の値で処理を分岐する
    sector_branch: Branch = foreach_flow.conditions()
    tech_path = sector_branch.condition(
        expression="flow.nodes.research_agent_node.sector.lower() == 'technology'",
    )
    financial_path = sector_branch.condition(
        expression="flow.nodes.research_agent_node.sector.lower() == 'financial services'",
    )
    default_path = sector_branch.condition(default=True)

    # Prompt ノード（Foreach 内）
    # 各パスで system_prompt の観点だけを変えてレポートを整形する
    prompt_tech = foreach_flow.prompt(
        name="prompt_tech",
        display_name="テック企業向けレポート整形",
        description="テクノロジー企業向けの提案観点でレポートを整形します。",
        system_prompt=(
            "あなたは法人営業の提案書作成を支援するアシスタントです。"
            "入力された企業の調査結果を、DX投資余力・クラウド移行状況・競合との差別化の"
            "3つの観点でまとめ、日本語の訪問前調査レポートを作成してください。"
        ),
        user_prompt="以下の調査結果をもとにレポートを作成してください。\n{summary}",
        llm="groq/openai/gpt-oss-120b",
        output_schema=ReportOutput,
    )

    prompt_financial = foreach_flow.prompt(
        name="prompt_financial",
        display_name="金融企業向けレポート整形",
        description="金融サービス企業向けの提案観点でレポートを整形します。",
        system_prompt=(
            "あなたは法人営業の提案書作成を支援するアシスタントです。"
            "入力された企業の調査結果を、規制対応コスト・業務効率化・セキュリティ課題の"
            "3つの観点でまとめ、日本語の訪問前調査レポートを作成してください。"
        ),
        user_prompt="以下の調査結果をもとにレポートを作成してください。\n{summary}",
        llm="groq/openai/gpt-oss-120b",
        output_schema=ReportOutput,
    )

    prompt_default = foreach_flow.prompt(
        name="prompt_default",
        display_name="汎用レポート整形",
        description="業種を問わない汎用フォーマットでレポートを整形します。",
        system_prompt=(
            "あなたは法人営業の提案書作成を支援するアシスタントです。"
            "入力された企業の調査結果を、財務状況のサマリーと主要な提案機会の"
            "2つの観点でまとめ、日本語の訪問前調査レポートを作成してください。"
        ),
        user_prompt="以下の調査結果をもとにレポートを作成してください。\n{summary}",
        llm="groq/openai/gpt-oss-120b",
        output_schema=ReportOutput,
    )

    # Foreach 内のエッジ定義
    foreach_flow.edge(START, research_node)
    foreach_flow.edge(research_node, sector_branch)
    foreach_flow.edge(tech_path, prompt_tech)
    foreach_flow.edge(financial_path, prompt_financial)
    foreach_flow.edge(default_path, prompt_default)
    foreach_flow.edge(prompt_tech, END)
    foreach_flow.edge(prompt_financial, END)
    foreach_flow.edge(prompt_default, END)

    # メインフローのエッジ定義
    aflow.sequence(START, foreach_flow, END)

    return aflow
```

!!! note
    - `@flow` デコレータに **`output_schema=FlowOutput`** と **`suppress_agent_summarization=False`** を必ず指定してください（Step 1 と同様の理由）。
    - `foreach_flow.conditions()` で Branch ノードを作成します。
    - `expression` には Python 式を文字列で指定します。`flow.nodes.<ノード名>.<フィールド名>` の形式で前のノードの出力を参照できます。
    - `default=True` を指定した条件は、どの条件にも一致しない場合に実行されます。
    - `foreach_flow.prompt()` で Prompt ノードを作成します。3つのノードは `system_prompt` の観点だけが異なります。
    - `user_prompt` の `{summary}` は前のノード（`research_agent_node`）の出力フィールド `summary` に自動マッピングされます。

フローを再インポートします。
```
orchestrate tools import -k flow -f ./flow/visit_report_flow_<イニシャル>.py
```

チャットで以下のように入力して、業種別に整形されたレポートが返ってくることを確認してください。
```
IBM、Microsoft、Visaの3社の訪問前調査レポートを作成してください。
```

- IBM・Microsoft（Technology）はDX投資余力・クラウド移行・競合比較の観点でまとめられること
- Visa（Financial Services）は規制対応・業務効率化・セキュリティの観点でまとめられること

をそれぞれ確認してください。

!!! note
    **Show Reasoning** で Branch ノードの分岐結果と、それぞれの Prompt ノードが呼ばれていることを確認してみましょう。

---

## フローの管理コマンド

フローはツールとして管理されます。通常のツールと同じコマンドが使えます。

| コマンド | 内容 |
|---------|------|
| `orchestrate tools list` | ツール（フロー含む）の一覧を表示 |
| `orchestrate tools import -k flow -f <file>` | フローのインポート（更新） |
| `orchestrate tools export -n <name> -o <file>` | フローのエクスポート |
| `orchestrate tools remove -n <name>` | フローの削除 |

## お疲れさまでした！

このLabでは、ADKを用いて Agentic Workflow（フロー）を構築し、既存の `finance_agent_<イニシャル>` をエージェントノードとして活用する手順について学びました。

- **Foreach Node** でリストを反復処理し、複数企業を一括で処理できるようにしました
- **Agent Node** で `finance_agent_<イニシャル>` をフローのノードとして組み込みました
- （オプション）**Branch Node** で業種に応じて処理を切り替えました
- （オプション）**Prompt Node** で LLM を直接呼び出し、業種別の観点でレポートを整形しました

フローを使うことで、エージェントを「会話の相手」としてではなく「処理の部品」として活用し、より複雑な業務ロジックを自動化できます。

---

## 発展：Toolkit について

このシナリオでは `get_stock_quote` と `get_company_info` を**個別のツール**としてインポートしました。これは最も手軽な方法ですが、フロー内で Foreach が実行されるたびに各ツールが呼び出されるため、ツール呼び出し数が多くなるほど起動オーバーヘッドが積み重なります。

ADKには、複数の関連ツールを1つのまとまりとして管理・実行する **Toolkit（ツールキット）** という仕組みがあります。

| 方式 | 起動モデル | 向いているケース |
|------|-----------|----------------|
| **スタンドアロンツール**（今回） | ツール呼び出しごとにプロセス起動（約100〜300ms のオーバーヘッド） | プロトタイプ・呼び出し頻度が低い場合 |
| **Toolkit** | 共有プロセスで実行（起動後はオーバーヘッドなし） | 頻繁に呼び出す複数の関連ツールをまとめたい場合 |

`get_stock_quote` と `get_company_info` のように**関連性が高く・フローから繰り返し呼ばれるツール**は、Toolkit としてまとめると呼び出しごとの待ち時間を削減できます。ただし、Toolkit 内の全ツールは**スレッドセーフ**である必要があります。

**ファイル構造サンプル**

スタンドアロンツール（今回）とToolkitに移行した場合のフォルダ構成の違いは以下の通りです。

```
# ── 今回（スタンドアロンツール）──────────────────────
tools/
├── get_stock_quote.py       # orchestrate tools import -k python -f で個別インポート
└── get_company_info.py      # orchestrate tools import -k python -f で個別インポート

# ── Toolkit に移行した場合 ─────────────────────────
finance_toolkit/             # ツールをまとめるフォルダ（package_root）
├── get_stock_quote.py       # @tool デコレータは変更不要
├── get_company_info.py      # @tool デコレータは変更不要
└── requirements.txt         # 共通の依存ライブラリ（yfinance など）
```

Toolkit に移行する場合のインポートコマンドは以下の通りです。

```bash
orchestrate toolkits add \
  --kind python \
  --name finance_toolkit_<イニシャル> \
  --description "株価・企業情報取得ツールキット" \
  --package_root ./finance_toolkit
```

!!! note "Toolkit を試すには"
    各ツールファイルの `@tool` デコレータや関数定義は変更不要です。フォルダにまとめて `toolkits add` コマンドを実行するだけで移行できます。詳細は [ADK 公式ドキュメント](https://developer.watson-orchestrate.ibm.com/tools/toolkits/python_toolkits) を参照してください。
