# ナレッジを活用したエージェントを作ってみよう！

これまでのLabでは、`finance_agent` に yfinance ツールを連携させ、企業のリアルタイム株価や財務指標を取得できるようにしました。しかし、リアルタイムの数値データだけでは「この企業にどんな提案をすべきか」「この業界ではどんな課題が語られているか」といった**文脈・ノウハウ**をエージェントが回答することはできません。

このLabでは、**ナレッジベース**（組み込み Milvus）を使って、社内の営業ノウハウ・人材業界トレンド情報をエージェントに組み込みます。完成後は以下のような役割分担が実現します。

| 情報の種類 | 取得手段 | 例 |
|----------|---------|---|
| リアルタイムの株価・財務指標 | ツール（yfinance） | 株価、PER、PBR |
| 業界知識・提案ノウハウ（社内文書） | **ナレッジベース（今回）** | 人材業界トレンド、営業ノウハウ集 |

!!! note
    このLabは **tool** のLabが完了していることを前提とします。`finance_agent` に `get_stock_quote` と `get_company_info` が追加されている状態から始めてください。

## 環境のactivate

1. SaaS環境がactivateされていることを確認します。
    ```
        orchestrate env list
    ```
    対象のSaaS環境に `*`（アスタリスク）が付いていれば準備完了です。まだの場合は以下のコマンドでactivateしてください。
    ```
        orchestrate env activate <your-env-name>
    ```

## ナレッジベースとは

watsonx Orchestrate のナレッジベースは、ドキュメントをベクトル化してインデックスに格納し、ユーザーの問い合わせに対して関連情報を検索・回答する仕組みです（RAG: Retrieval-Augmented Generation）。

ナレッジベースには以下の2種類があります。

| 種類 | 説明 | ユースケース |
|------|------|------------|
| **組み込み（Built-in）** | watsonx Orchestrate に内蔵された Milvus インスタンスを使用。ドキュメントをアップロードするだけで利用可能。 | 手軽に始めたい場合、既存インスタンスがない場合 |
| 外部（External） | 既存の Milvus / Elasticsearch インスタンスに接続。 | 既存の社内検索基盤を活用したい場合 |

このLabでは**組み込み（Built-in）**を使用します。

## ナレッジ用ドキュメントの格納

ハンズオン講師から配布された2つのドキュメントファイルを格納します。

1. `knowledge` フォルダを作成します。

    ```
        mkdir knowledge
    ```

2. 講師から受け取った以下の2ファイルを、作成した `knowledge` フォルダの中にコピーしてください。
    - `hr_industry_trends.txt` ─ 人材業界トレンドと市場動向
    - `hr_sales_knowledge.txt` ─ 人材ビジネス法人営業ノウハウ集

    !!! note
        ドキュメントの内容を確認し、どのような情報が含まれているかを把握しておいてください。
        ナレッジベースはPDF、DOCX、TXT、CSV、XLSX、PPTX、HTMLなどのフォーマットをサポートしています（Markdownは非対応）。

## ナレッジベースの作成

1. `knowledge` フォルダ配下に、以下の内容で `sales_knowledge_base_<イニシャル>.yaml` ファイルを作成します。

    ``` yaml title="sales_knowledge_base_<イニシャル>.yaml"
    spec_version: v1
    kind: knowledge_base
    name: sales_knowledge_base_<イニシャル>
    description: |
      人材ビジネス（派遣・紹介・RPO等）の法人営業担当者向け社内ナレッジベースです。
      人材業界の市場トレンド・業種別採用動向、および法人営業における提案ノウハウが含まれています。
      顧客企業の訪問前調査や、提案内容・クロージング戦略の検討に活用してください。
    documents:
      - hr_industry_trends.txt
      - hr_sales_knowledge.txt
    vector_index:
      embeddings_model_name: ibm/slate-125m-english-rtrvr-v2
    ```

    !!! note
        `embeddings_model_name` は省略可能です。省略した場合は `ibm/slate-125m-english-rtrvr-v2` がデフォルトとして使用されます。  
        `documents` にはYAMLファイルからの相対パスでドキュメントを指定します。

## ナレッジベースのインポート

1. 以下のコマンドでナレッジベースをインポートします。

    ```
        orchestrate knowledge-bases import -f ./knowledge/sales_knowledge_base_<イニシャル>.yaml
    ```

2. インポートが完了したら、以下のコマンドでナレッジベースの一覧を確認します。

    ```
        orchestrate knowledge-bases list
    ```

    `sales_knowledge_base_<イニシャル>` が表示されれば成功です。

3. ナレッジベースのインデックス構築には少し時間がかかります。以下のコマンドでステータスを確認してください。`Ready: true` と表示されたら利用可能な状態です。

    ```
        orchestrate knowledge-bases status --name sales_knowledge_base_<イニシャル>
    ```

    !!! note
        ドキュメントのサイズや内容によっては、インデックス構築に数十秒〜数分かかることがあります。`Ready: false` の場合はしばらく待ってから再度確認してください。


## エージェントへのナレッジベースの追加

作成したナレッジベースを `finance_agent_<イニシャル>` に紐付けます。

1. `agents/finance_agent_<イニシャル>.yaml` を開き、`knowledge_base` セクションと `description`・`instructions`・`welcome_content`・`starter_prompts` を以下のように更新して保存してください。

    ``` yaml title="finance_agent_<イニシャル>.yaml"
    spec_version: v1
    kind: native
    style: default
    name: finance_agent_<イニシャル>
    llm: groq/openai/gpt-oss-120b
    description: >
      企業情報・株価調査と人材営業提案を支援する、法人営業担当向けのエージェントです。
    instructions: >
      あなたは人材ビジネスの法人営業担当者の訪問前調査を支援するエージェントです。
      以下の2種類の情報源を使い分けて回答してください。
      - 株価や財務指標（PER、PBRなど）のリアルタイムデータはツールを使用して取得してください。
      - 人材業界のトレンド情報や営業ノウハウについてはナレッジベースを参照してください。
      回答は必ず日本語で行ってください。
    knowledge_base:
      - sales_knowledge_base_<イニシャル>
    welcome_content:
      welcome_message: "訪問前企業調査エージェント"
      description: "訪問前の企業調査・人材提案準備をサポートします"
    starter_prompts:
      is_default_prompts: false
      prompts:
        - id: "prompt_id_1"
          title: "人材業界のトレンド"
          subtitle: "最近の人材業界の動向を確認します。"
          prompt: "最近の人材業界の主要なトレンドを教えてください。"
          state: "active"
        - id: "prompt_id_2"
          title: "IT・通信業向け人材提案"
          subtitle: "IT・通信業への人材提案で押さえるべきポイントを確認します。"
          prompt: "IT・通信業のクライアントへの人材派遣・紹介提案で押さえておくべきポイントを教えてください。"
          state: "active"
        - id: "prompt_id_3"
          title: "製造業向け人材提案"
          subtitle: "製造業への人材提案で押さえるべきポイントを確認します。"
          prompt: "製造業のクライアントへの人材派遣・紹介提案で押さえておくべきポイントを教えてください。"
          state: "active"
    guidelines:
    - display_name: "大阪出身"
      condition: "顧客が大阪出身"
      action: "大阪弁で会話してください。"
    tools:
      - get_stock_quote
      - get_company_info
    ```

    !!! note
        `knowledge_base` にはナレッジベース名をリストで指定します。1つのエージェントに複数のナレッジベースを割り当てることも可能です。

2. 以下のコマンドでエージェントを更新します。

    ```
        orchestrate agents import -f ./agents/finance_agent_<イニシャル>.yaml
    ```

## エージェントの動作確認

1. watsonx Orchestrate SaaSのチャットUIにアクセスし、**New Chat** をクリックして `finance_agent_<イニシャル>` を開きます。スターター・プロンプトが3つ表示されているはずです。

2. まず、ナレッジベースが正しく機能しているか確認します。**「人材業界のトレンド」** をクリックしてみましょう。

    ナレッジベースに格納した `hr_industry_trends.txt` の内容をもとに回答が返ってくるはずです。

3. 次に、ツールとナレッジの**組み合わせ**を体験します。チャットを更新して、以下のように入力してみましょう。

    ```
        IBMへの訪問前に確認すべき財務情報と、提案時のポイントを教えてください。
    ```

    エージェントが以下の2つを組み合わせて回答することを確認してください。
    - `get_stock_quote` / `get_company_info` ツールで取得したリアルタイムの財務データ
    - ナレッジベースから検索した「人材業界トレンド・営業ノウハウ」

    !!! note
        **Show Reasoning** をクリックして展開すると、ツール呼び出しとナレッジ検索がどのように実行されたかを確認することができます。

4. ナレッジベースにない情報を聞いてみましょう。

    ```
        IBMの創業者は誰ですか？
    ```

    ナレッジベースに含まれていない情報はLLMの学習データから回答されます。ナレッジベースの情報と区別して回答されることを確認してください。

## ナレッジベースの管理コマンド

| コマンド | 内容 |
|---------|------|
| `orchestrate knowledge-bases list` | ナレッジベースの一覧を表示 |
| `orchestrate knowledge-bases status --name <name>` | ナレッジベースのステータスを確認 |
| `orchestrate knowledge-bases import -f <file>` | ナレッジベースのインポート（更新） |
| `orchestrate knowledge-bases export -n <name> -o <file>` | ナレッジベースの設定をエクスポート |
| `orchestrate knowledge-bases remove --name <name>` | ナレッジベースの削除 |

## お疲れさまでした！
このLabでは、ADKを用いて組み込みナレッジベースを作成し、既存の `finance_agent_<イニシャル>` に追加する手順について学びました。
**ツール（リアルタイムデータ）＋ナレッジ（社内文書）** を組み合わせることで、LLMの学習データにない社内固有の情報をエージェントに持たせることができます。これはRAG（Retrieval-Augmented Generation）の典型的なユースケースです。
