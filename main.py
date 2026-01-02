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
    if os.environ.get("GITHUB_ACTIONS") == "true":
        chrome_options.add_argument("--headless")
    
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument('--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    all_results = []
    page = 1

    try:
        while True:
            url = f"https://haomiru.shop/view/category/ct1-1?page={page}"
            print(f"ページ {page} を取得中...")
            driver.get(url)
            time.sleep(5) # 読み込み待ち

            # 商品名要素を取得
            names = driver.find_elements(By.CLASS_NAME, "name")
            
            # もし商品が見つからなければ、最後のページを超えたと判断して終了
            if not names:
                print("次のページがないため終了します。")
                break

            for name_el in names:
                try:
                    product_name = name_el.text.strip()
                    if not product_name: continue

                    parent = name_el.find_element(By.XPATH, "./..") 
                    
                    try:
                        price = parent.find_element(By.CLASS_NAME, "price").text.strip()
                    except:
                        price = "価格不明"

                    is_soldout = "soldout" in parent.get_attribute("innerHTML").lower()
                    status = "[売り切れ]" if is_soldout else "[販売中]"
                    
                    all_results.append(f"{status} {product_name} : {price}")
                except:
                    continue
            
            # 無限ループ防止（最大10ページ程度に制限しておくと安全）
            if page >= 10:
                break
                
            page += 1

        return "\n".join(all_results)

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
    results_list: ["status name : price", ...] のリストを受け取る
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
        # 空行や無効な行をスキップ
        if " : " not in line:
            continue
            
        # 「販売中」が含まれている、かつ「売り切れ」が含まれていないことを確認
        if "[販売中]" in line and "[売り切れ]" not in line:
            try:
                # 文字列を分割
                # 例: "[販売中] 商品名 : ￥1,210"
                content = line.replace("[販売中] ", "").strip()
                parts = content.split(" : ")
                
                if len(parts) < 2:
                    continue
                    
                name = parts[0]
                price_str = parts[1]
                
                # 数字以外をすべて取り除いて数値化（カンマや￥、空文字対策）
                price_val = re.sub(r'\D', '', price_str)
                price_num = int(price_val) if price_val else 0
                
                parsed_data.append({
                    "name": name, 
                    "price_str": price_str, 
                    "price_num": price_num
                })
            except Exception as e:
                print(f"行の解析中にエラー（スキップします）: {line} -> {e}")
                continue

    # 2. 価格の安い順にソート
    sorted_data = sorted(parsed_data, key=lambda x: x["price_num"])

    # 販売中が0件の場合の処理
    if not sorted_data:
        print("判定の結果、送信対象となる『販売中』の商品が見つかりませんでした。")
        # デバッグ用に受け取ったリストの最初の3件を表示
        print(f"受信データサンプル: {results_list[:3]}")
        return

    # 3. HTMLテーブルの作成
    table_rows = ""
    for item in sorted_data:
        table_rows += f"""
        <tr>
            <td style="border:1px solid #ccc; padding:8px;">{item['name']}</td>
            <td style="border:1px solid #ccc; padding:8px; text-align:right;">{item['price_str']}</td>
        </tr>
        """

    html_body = f"""
    <html>
    <body style="font-family: sans-serif;">
        <h2 style="color: #2c3e50;">【在庫あり】植物販売リスト（価格の安い順）</h2>
        <h2> https://haomiru.shop/view/category/ct1-1?page=1</h2>
        <p>現在、販売中の商品は <strong>{len(sorted_data)} 件</strong> です。</p>
        <table style="border-collapse:collapse; width:100%; max-width: 600px;">
            <thead>
                <tr style="background-color:#f2f2f2; text-align: left;">
                    <th style="border:1px solid #ccc; padding:8px;">商品名</th>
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

    # 4. メールの作成 (HTML形式)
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
        print(f"HTMLメール送信成功！ (販売中: {len(sorted_data)}件)")
    except Exception as e:
        print(f"メール送信エラー: {e}")

import requests
import json

def save_to_spreadsheet(data_list):
    # GitHubのSecrets「GAS_URL」を使用（直書きよりSecrets推奨です）
    gas_url = os.environ.get("GAS_URL")
    # テスト用に一時的に直書きされている場合はこちらが優先されます
    if not gas_url:
        print("GASのURLが設定されていません。")
        return

    formatted_data = []
    for line in data_list:
        if " : " in line:
            status_name, price_str = line.split(" : ")
            status = status_name.split(" ")[0]
            name = status_name.replace(status, "").strip()
            
            # --- 価格を数値に変換する処理を追加 ---
            try:
                # 数字以外の文字（￥, カンマ, 税込など）をすべて削除
                price_num = int(re.sub(r'\D', '', price_str))
            except:
                price_num = 0  # 変換できない場合は0にする
            
            formatted_data.append([status, name, price_num])

    payload = {"data": formatted_data}
    
    try:
        # JSON形式で送信
        response = requests.post(gas_url, data=json.dumps(payload), headers={'Content-Type': 'application/json'})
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