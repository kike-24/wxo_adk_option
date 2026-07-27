# プラグインでアクセス制御をしてみよう！

これまでの Lab では `report_agent` を誰でも呼び出せる状態で構築してきました。しかし実際の業務では「このエージェントは営業部のメンバーにしか使わせたくない」といったアクセス制御が必要になります。

このLabでは、**Pre-invoke プラグイン**を使って `report_agent` に対するアクセス制御を実装します。
プラグイン内の **定数フラグ** と **拒否ユーザーリスト** でアクセスを制御する設計にするため、設定変更は該当箇所を書き換えて再インポートするだけです。

| 機能 | 役割 |
|------|------|
| **Pre-invoke プラグイン** | ユーザーの発話がエージェントに届く前に割り込み、アクセスを許可・拒否する |
| **ALLOW_ACCESS フラグ** | `False` にするだけで全員拒否（メンテナンスモード）に切り替えられる |
| **DENIED_USERS リスト** | 拒否したいユーザーのメールアドレスを列挙する |

!!! note
    このLabは **フロー Lab** が完了していることを前提とします。`report_agent_<イニシャル>` が構築済みの状態から始めてください。

## 環境のactivate

1. SaaS環境がactivateされていることを確認します。
    ```
    orchestrate env list
    ```
    対象のSaaS環境に `*`（アスタリスク）が付いていれば準備完了です。まだの場合は以下のコマンドでactivateしてください。
    ```
    orchestrate env activate <your-env-name>
    ```

## プラグインとは

プラグインは、エージェントの処理フローに割り込む Python ツールです。  
エージェントが「何を話すか」を担うのに対し、プラグインは「そもそも処理を続けてよいか」を判断します。

| 種類 | タイミング | 用途例 |
|------|-----------|-------|
| **Pre-invoke（事前）** | エージェントが応答を生成する前 | アクセス制御・入力フィルタリング |
| Post-invoke（事後） | エージェントが応答を返した後 | 出力マスキング・コンプライアンスチェック |

このLabでは Pre-invoke プラグインを使います。プラグインは `continue_processing` フラグで処理の継続・中断を制御します。

```
ユーザーの発話
    ↓
Pre-invoke プラグイン ──→ continue_processing = False ──→ 拒否メッセージを返す
    ↓ True
エージェントが応答を生成
    ↓
ユーザーに返答
```

## Step 1：プラグインの作成とインポート

1. `plugins` フォルダを作成し、以下の内容で `sales_access_plugin_<イニシャル>.py` を作成します。

    ``` python title="sales_access_plugin_<イニシャル>.py"
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
    from ibm_watsonx_orchestrate.agent_builder.tools.types import (
        PythonToolKind,
        PluginContext,
        AgentPreInvokePayload,
        AgentPreInvokeResult,
    )

    # ============================================================
    # アクセス制御設定
    # ここを変更して orchestrate tools import で再インポートするだけで
    # アクセス制御の設定を切り替えられます。
    # ============================================================

    # 【モード切り替え】
    # True  : DENIED_USERS リストにいるユーザーのみ拒否（それ以外は全員許可）
    # False : 全員拒否（メンテナンス時など）
    ALLOW_ACCESS = True

    # 【拒否ユーザーリスト】
    # ALLOW_ACCESS = True のときのみ有効。
    # 拒否したいユーザーのメールアドレスを追加してください。
    DENIED_USERS = [
        # "user_a@example.com",
        # "user_b@example.com",
    ]


    @tool(
        description="営業部メンバーのみ report_agent_<イニシャル> へのアクセスを許可するプラグイン",
        kind=PythonToolKind.AGENTPREINVOKE,
    )
    def sales_access_plugin_<イニシャル>(
        plugin_context: PluginContext,
        agent_pre_invoke_payload: AgentPreInvokePayload,
    ) -> AgentPreInvokeResult:
        """営業部メンバーのみ report_agent_<イニシャル> へのアクセスを許可するプラグイン。

        Args:
            plugin_context (PluginContext): プラグインのコンテキスト情報。
            agent_pre_invoke_payload (AgentPreInvokePayload): エージェントへの入力ペイロード。

        Returns:
            AgentPreInvokeResult: 処理継続フラグと（拒否時の）メッセージを含む結果。
        """
        result = AgentPreInvokeResult(modified_payload=agent_pre_invoke_payload)

        # 全員拒否モード（メンテナンス時など）
        if not ALLOW_ACCESS:
            result.continue_processing = False
            result.modified_payload = (
                "このエージェントは現在メンテナンス中です。"
                "しばらくお待ちください。"
            )
            return result

        # ユーザーのメールアドレスを取得
        user_email = plugin_context.state.get("context", {}).get("wxo_email_id", "")

        # 拒否リストに含まれているか確認
        if user_email in DENIED_USERS:
            result.continue_processing = False
            result.modified_payload = (
                "このエージェントは営業部のメンバーのみ利用可能です。"
                "アクセス権が必要な場合は管理者にお問い合わせください。"
            )
            return result

        # アクセス許可
        result.continue_processing = True
        return result
    ```

    !!! note
        - `kind=PythonToolKind.AGENTPREINVOKE` を指定することで、このツールがプラグインとして動作します。
        - `plugin_context.state` にはユーザーのメールアドレス（`wxo_email_id`）などが含まれており、Connectionなしで利用できます。
        - `ALLOW_ACCESS = False` にすると全員拒否（メンテナンスモード）になります。
        - `DENIED_USERS` リストにメールアドレスを追加すると、そのユーザーだけ拒否できます。
        - 設定を変更したあとは再インポートが必要です。

    !!! note "アクセス制御の切り替え方法"
        | やりたいこと | 設定 |
        |---|---|
        | 全員許可（制御なし） | `ALLOW_ACCESS = True`、`DENIED_USERS = []` |
        | 特定ユーザーだけ拒否 | `ALLOW_ACCESS = True`、`DENIED_USERS` にメールアドレスを追加 |
        | 全員拒否（メンテナンス） | `ALLOW_ACCESS = False` |

2. プラグインをインポートします。
    ```
    orchestrate tools import -k python \
      -f ./plugins/sales_access_plugin_<イニシャル>.py
    ```

3. インポートが完了したら、ツールの一覧を確認します。
    ```
    orchestrate tools list
    ```
    `sales_access_plugin_<イニシャル>` が表示されれば成功です。

## Step 2：report_agent_<イニシャル> にプラグインを紐づけ

作成したプラグインを `report_agent_<イニシャル>` に紐づけます。

1. `agents/report_agent_<イニシャル>.yaml` を開き、`plugins` セクションを追加して保存してください。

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
    plugins:
      agent_pre_invoke:
        - plugin_name: sales_access_plugin_<イニシャル>
    welcome_content:
      welcome_message: "訪問前調査レポート一括生成エージェント"
      description: "企業リストを渡すと、各社の訪問前調査レポートを一括生成します"
    starter_prompts:
      is_default_prompts: false
      prompts:
        - id: "prompt_id_1"
          title: "3社の調査レポート"
          subtitle: "IBM・Microsoft・Visaの訪問前調査レポートを一括生成します。"
          prompt: "IBM、Microsoft、Visaの3社の訪問前調査レポートを作成してください。"
          state: "active"
    ```

    !!! note
        `plugins.agent_pre_invoke` にプラグイン名をリストで指定します。複数のプラグインを登録することも可能で、リストの順番に実行されます。

2. `report_agent_<イニシャル>` を更新します。
    ```
    orchestrate agents import -f ./agents/report_agent_<イニシャル>.yaml
    ```

## Step 3：動作確認

プラグイン適用後の動作を2段階で確認します。まず `ALLOW_ACCESS = False`（全員拒否）でプラグインが正しく割り込むことを確認し、次に `ALLOW_ACCESS = True`（許可）に切り替えてエージェントが正常に動作することを確認します。

!!! note
    フロー Lab でエージェントの正常動作は確認済みのため、ここではプラグイン起因の挙動に絞って確認します。

### アクセス拒否の確認（ALLOW_ACCESS: False）

1. `sales_access_plugin_<イニシャル>.py` の `ALLOW_ACCESS` を `False` に変更します。
    ```python
    ALLOW_ACCESS = False
    ```

2. プラグインを再インポートします。
    ```
    orchestrate tools import -k python \
      -f ./plugins/sales_access_plugin_<イニシャル>.py
    ```

3. チャットUIで `report_agent_<イニシャル>` を開き、スターター・プロンプト **「3社の調査レポート」** をクリックします。

4. `Plugin execution failed during initial pre-invocation. Please try again.` というメッセージが返ってくることを確認してください。

    !!! note
        「failed」という文言ですが、これはプラグインがエラーで落ちたわけではありません。プラグインが正常に実行され `continue_processing = False` を返したとき、プラットフォームが表示する英語の固定メッセージです。

    !!! note
        **Show Reasoning** をクリックすると、プラグインが実行されて `continue_processing = False` が返り、エージェントの処理が止まったことを確認できます。

### アクセス許可の確認（ALLOW_ACCESS: True）

1. `sales_access_plugin_<イニシャル>.py` の `ALLOW_ACCESS` を `True` に戻します。
    ```python
    ALLOW_ACCESS = True
    ```

2. プラグインを再インポートします。
    ```
    orchestrate tools import -k python \
      -f ./plugins/sales_access_plugin_<イニシャル>.py
    ```

3. 再度 `report_agent_<イニシャル>` にメッセージを送り、レポートが生成されることを確認してください。

## プラグインの管理コマンド

| コマンド | 内容 |
|---------|------|
| `orchestrate tools list` | ツール（プラグイン含む）の一覧を表示 |
| `orchestrate tools import -k python -f <file>` | プラグインのインポート（更新） |
| `orchestrate tools remove -n <name>` | プラグインの削除 |

## お疲れさまでした！

このLabでは、ADKを用いて Pre-invoke プラグインを作成し、`report_agent_<イニシャル>` にアクセス制御を実装する手順について学びました。

- **Pre-invoke プラグイン** でエージェントへのアクセスを許可・拒否できることを確認しました
- **`ALLOW_ACCESS` フラグ** を切り替えるだけで全員許可・全員拒否を制御できることを体験しました
- **`DENIED_USERS` リスト** に特定ユーザーのメールアドレスを追加することで、きめ細かなアクセス制御ができることを学びました
- `continue_processing = False` を返すとエージェントの処理が止まり、拒否メッセージがユーザーに返ることを確認しました

プラグインを使うことで、エージェントの動作ロジックに手を触れることなく、アクセス制御・入力フィルタリング・出力マスキングといったセキュリティ要件を後付けで追加できます。
