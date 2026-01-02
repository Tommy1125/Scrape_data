import os
import smtplib
import time
from email.mime.text import MIMEText
from email.utils import formatdate

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

import os
from dotenv import load_dotenv  # 追加されているか確認

# 実行中のスクリプトと同じ場所にある .env を読み込む
load_dotenv()

def scrape_haomiru():
    chrome_options = Options()
    # GitHub Actionsで動かす場合はヘッドレスモード（画面なし）にする
    if os.environ.get("GITHUB_ACTIONS") == "true":
        chrome_options.add_argument("--headless")
    
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument('--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    # WebDriverのセットアップ
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    all_results = []
    page = 1

    try:
        while True:
            url = f"https://haomiru.shop/view/category/ct1-1?page={page}"
            print(f"ページ {page} を取得中...")
            driver.get(url)
            
            # ページ読み込み時間を十分に確保
            time.sleep(5) 

            # 1. 商品名要素をすべて取得
            names = driver.find_elements(By.CLASS_NAME, "name")
            
            # 商品が見つからなければ、最後のページを超えたと判断して終了
            if not names:
                print(f"ページ {page} に商品が見つからないため、終了します。")
                break

            for name_el in names:
                try:
                    product_name = name_el.text.strip()
                    if not product_name: continue

                    # 2. 親要素である <a> タグを取得（ここにURLと価格が含まれている）
                    # <a> <span class="name">...</span> <span class="price">...</span> </a>
                    link_element = name_el.find_element(By.XPATH, "./..") 
                    
                    # 3. 商品詳細ページのURLを取得
                    product_url = link_element.get_attribute("href")
                    
                    # 4. 価格を取得
                    try:
                        price = link_element.find_element(By.CLASS_NAME, "price").text.strip()
                    except:
                        price = "価格不明"

                    # 5. 売り切れ判定（親要素のHTML内に soldout というクラス名があるか確認）
                    # または figure 等に soldout クラスがついている場合を考慮
                    inner_html = link_element.get_attribute("innerHTML").lower()
                    is_soldout = "soldout" in inner_html
                    status = "[売り切れ]" if is_soldout else "[販売中]"
                    
                    # 結果を : 区切りで追加
                    all_results.append(f"{status} {product_name} : {price} : {product_url}")
                except Exception as e:
                    # 1件エラーがあっても他の商品は処理を続ける
                    print(f"商品取得スキップ: {e}")
                    continue
            
            # 無限ループ防止（必要に応じて調整）
            if page >= 10:
                print("最大ページ数に達しました。")
                break
                
            page += 1

        # 全データを1つの文字列にまとめて返す
        return "\n".join(all_results)

    except Exception as e:
        print(f"スクレイピング中に致命的なエラーが発生しました: {e}")
        return ""
    finally:
        driver.quit()
import re
from email.mime.multipart import MIMEMultipart

import re
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def send_email(results_list):
    """
    results_list: ["status name : price : url", ...] のリストを受け取る
    """
    FROM_ADDRESS = os.environ.get("GMAIL_ADDRESS")
    MY_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD")
    TO_ADDRESS = FROM_ADDRESS

    if not FROM_ADDRESS or not MY_PASSWORD:
        print("メール設定（環境変数）が足りないため、メール送信をスキップします。")
        return

    # 1. データの整形とフィルタリング
    parsed_data = []
    for line in results_list:
        if " : " not in line:
            continue
            
        if "[販売中]" in line and "[売り切れ]" not in line:
            try:
                # 分割して商品名、価格、URLを取得
                content = line.replace("[販売中] ", "").strip()
                parts = content.split(" : ")
                
                if len(parts) < 3: # 名前、価格、URLの3つが必要
                    continue
                    
                name = parts[0]
                price_str = parts[1]
                product_url = parts[2]
                
                price_val = re.sub(r'\D', '', price_str)
                price_num = int(price_val) if price_val else 0
                
                parsed_data.append({
                    "name": name, 
                    "price_str": price_str, 
                    "price_num": price_num,
                    "url": product_url
                })
            except Exception as e:
                print(f"行の解析エラー: {e}")
                continue

    # 2. 安い順にソート
    sorted_data = sorted(parsed_data, key=lambda x: x["price_num"])

    if not sorted_data:
        print("送信対象となる『販売中』の商品が見つかりませんでした。")
        return

    # 3. HTMLテーブルの作成（商品名にリンクを付与）
    table_rows = ""
    for item in sorted_data:
        table_rows += f"""
        <tr>
            <td style="border:1px solid #ccc; padding:8px;">
                <a href="{item['url']}" style="color: #1a73e8; text-decoration: none;">{item['name']}</a>
            </td>
            <td style="border:1px solid #ccc; padding:8px; text-align:right;">{item['price_str']}</td>
        </tr>
        """

    html_body = f"""
    <html>
    <body style="font-family: sans-serif; color: #333;">
        <h2 style="color: #2c3e50;">【在庫あり】植物販売リスト（価格の安い順）</h2>
        <p style="margin-bottom: 20px;">
            <a href="https://haomiru.shop/view/category/ct1-1?page=1" style="background-color: #4CAF50; color: white; padding: 10px 15px; text-decoration: none; border-radius: 5px;">ショップのカテゴリページを見る</a>
        </p>
        <p>現在、販売中の商品は <strong>{len(sorted_data)} 件</strong> です。商品名をクリックすると詳細ページへ移動します。</p>
        <table style="border-collapse:collapse; width:100%; max-width: 600px;">
            <thead>
                <tr style="background-color:#f2f2f2; text-align: left;">
                    <th style="border:1px solid #ccc; padding:8px;">商品名（クリックで移動）</th>
                    <th style="border:1px solid #ccc; padding:8px; width: 120px;">価格</th>
                </tr>
            </thead>
            <tbody>
                {table_rows}
            </tbody>
        </table>
        <p style="font-size: 12px; color: #7f8c8d; margin-top: 20px;">※このメールはシステムより自動送信されています。</p>
    </body>
    </html>
    """

    # 4. メールの作成
    msg = MIMEMultipart()
    msg['Subject'] = f"【自動配信】植物販売中リスト（全{len(sorted_data)}件）"
    msg['From'] = FROM_ADDRESS
    msg['To'] = TO_ADDRESS
    msg.attach(MIMEText(html_body, 'html'))

    try:
        smtpobj = smtplib.SMTP('smtp.gmail.com', 587)
        smtpobj.starttls()
        smtpobj.login(FROM_ADDRESS, MY_PASSWORD)
        smtpobj.sendmail(FROM_ADDRESS, TO_ADDRESS, msg.as_string())
        smtpobj.close()
        print(f"HTMLメール送信成功！ (リンク付き: {len(sorted_data)}件)")
    except Exception as e:
        print(f"メール送信エラー: {e}")

import requests
import json

def save_to_spreadsheet(data_list):
    gas_url = os.environ.get("GAS_URL")
    if not gas_url:
        print("GASのURLが設定されていません。")
        return

    formatted_data = []
    for line in data_list:
        # URLが含まれるため、分割の条件をチェック
        # 期待される形式: "[ステータス] 名前 : 価格 : URL"
        if " : " in line:
            parts = line.split(" : ")
            
            # 要素が3つ（ステータス名、価格、URL）あるか確認
            if len(parts) >= 3:
                status_name = parts[0]
                price_str = parts[1]
                url = parts[2] # URLを取得

                # ステータスと名前を分離
                status = status_name.split(" ")[0] # [販売中]
                name = status_name.replace(status, "").strip()
                
                # 価格を数値に変換
                try:
                    price_num = int(re.sub(r'\D', '', price_str))
                except:
                    price_num = 0
                
                # スプレッドシートの1行分を作成（4列目としてURLを追加）
                formatted_data.append([status, name, price_num, url])

    # GASに送るデータを作成
    payload = {"data": formatted_data}
    
    try:
        response = requests.post(
            gas_url, 
            data=json.dumps(payload), 
            headers={'Content-Type': 'application/json'},
            timeout=10 # タイムアウト設定を追加しておくと安全
        )
        print("スプレッドシートへの保存結果:", response.text)
    except Exception as e:
        print("スプレッドシート保存エラー:", e)

if __name__ == "__main__":
    print("スクレイピング開始...")
    content = scrape_haomiru()
    
    if content:
        # 1. 取得した生のデータを確認（デバッグ用）
        print("--- 取得データ確認 ---")
        print(content[:200]) # 最初の200文字だけ表示
        print("--------------------")

        # 2. 文字列を改行で分割して「リスト」にする
        results_list = content.split("\n")

        # 3. スプレッドシート保存
        save_to_spreadsheet(results_list)
        
        # 4. メール送信（リストを渡す）
        send_email(results_list)
    else:
        print("データが取得できませんでした。")