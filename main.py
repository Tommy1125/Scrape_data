import os
import time
import re
import json
import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

# .envファイルの読み込み（ローカルテスト用）
load_dotenv()

def scrape_haomiru():
    chrome_options = Options()
    if os.environ.get("GITHUB_ACTIONS") == "true":
        chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    all_results = []
    page = 1

    try:
        while True:
            url = f"https://haomiru.shop/view/category/ct1-1?page={page}"
            print(f"ページ {page} を取得中...")
            driver.get(url)
            time.sleep(5) 

            names = driver.find_elements(By.CLASS_NAME, "name")
            if not names:
                print("次のページがないため終了します。")
                break

            for name_el in names:
                try:
                    product_name = name_el.text.strip()
                    if not product_name: continue

                    # 親要素 <a> タグ
                    link_element = name_el.find_element(By.XPATH, "./..") 
                    product_url = link_element.get_attribute("href")
                    
                    # 画像URLを取得
                    try:
                        img_el = link_element.find_element(By.TAG_NAME, "img")
                        img_url = img_el.get_attribute("src")
                    except:
                        img_url = ""

                    # 価格を取得
                    try:
                        price = link_element.find_element(By.CLASS_NAME, "price").text.strip()
                    except:
                        price = "価格不明"

                    # 売り切れ判定
                    inner_html = link_element.get_attribute("innerHTML").lower()
                    status = "[売り切れ]" if "soldout" in inner_html else "[販売中]"
                    
                    # データを区切り文字「 : 」で結合
                    all_results.append(f"{status} {product_name} : {price} : {product_url} : {img_url}")
                except:
                    continue
            
            if page >= 10: break
            page += 1

        return "\n".join(all_results)
    finally:
        driver.quit()

def save_to_spreadsheet(results_list):
    gas_url = os.environ.get("GAS_URL")
    if not gas_url:
        print("GAS_URLが設定されていないためスキップします。")
        return

    formatted_data = []
    for line in results_list:
        parts = line.split(" : ")
        if len(parts) >= 4:
            status_name = parts[0]
            price_str = parts[1]
            url = parts[2]
            img_url = parts[3]

            status = status_name.split(" ")[0]
            name = status_name.replace(status, "").strip()
            price_num = int(re.sub(r'\D', '', price_str)) if re.sub(r'\D', '', price_str) else 0
            
            # スプレッドシートには 5列分送る
            formatted_data.append([status, name, price_num, url, img_url])

    if formatted_data:
        try:
            response = requests.post(gas_url, json={"data": formatted_data}, timeout=10)
            print("スプレッドシート保存結果:", response.text)
        except Exception as e:
            print(f"スプレッドシート保存エラー: {e}")

def send_email(results_list):
    FROM_ADDRESS = os.environ.get("GMAIL_ADDRESS")
    MY_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD")
    if not FROM_ADDRESS or not MY_PASSWORD:
        print("メール設定が足りません。")
        return

    parsed_data = []
    for line in results_list:
        if "[販売中]" in line and " : " in line:
            parts = line.replace("[販売中] ", "").split(" : ")
            if len(parts) >= 3:
                name = parts[0]
                price_str = parts[1]
                url = parts[2]
                img_url = parts[3] if len(parts) >= 4 else ""
                price_num = int(re.sub(r'\D', '', price_str)) if re.sub(r'\D', '', price_str) else 0
                
                parsed_data.append({"name": name, "price_str": price_str, "price_num": price_num, "url": url, "img_url": img_url})

    sorted_data = sorted(parsed_data, key=lambda x: x["price_num"])
    if not sorted_data:
        print("販売中の商品がありませんでした。")
        return

    table_rows = ""
    for item in sorted_data:
        img_tag = f'<img src="{item["img_url"]}" width="80">' if item["img_url"] else "No Image"
        table_rows += f"""
        <tr>
            <td style="border:1px solid #ccc; padding:8px; text-align:center;">{img_tag}</td>
            <td style="border:1px solid #ccc; padding:8px;"><a href="{item['url']}">{item['name']}</a></td>
            <td style="border:1px solid #ccc; padding:8px; text-align:right;">{item['price_str']}</td>
        </tr>
        """

    html_body = f"""
    <html>
    <body>
        <h2 style="color: #2c3e50;">【画像付き】植物販売中リスト（安い順）</h2>
        <table style="border-collapse:collapse; width:100%;">
            <thead>
                <tr style="background-color:#f2f2f2;">
                    <th style="border:1px solid #ccc; padding:8px;">画像</th>
                    <th style="border:1px solid #ccc; padding:8px;">商品名</th>
                    <th style="border:1px solid #ccc; padding:8px;">価格</th>
                </tr>
            </thead>
            <tbody>{table_rows}</tbody>
        </table>
    </body>
    </html>
    """

    msg = MIMEMultipart()
    msg['Subject'] = f"【自動配信】植物リスト（全{len(sorted_data)}件）"
    msg['From'] = FROM_ADDRESS
    msg['To'] = FROM_ADDRESS
    msg.attach(MIMEText(html_body, 'html'))

    try:
        smtpobj = smtplib.SMTP('smtp.gmail.com', 587)
        smtpobj.starttls()
        smtpobj.login(FROM_ADDRESS, MY_PASSWORD)
        smtpobj.sendmail(FROM_ADDRESS, FROM_ADDRESS, msg.as_string())
        smtpobj.close()
        print("画像付きメール送信成功！")
    except Exception as e:
        print(f"メール送信エラー: {e}")

if __name__ == "__main__":
    content = scrape_haomiru()
    if content:
        results_list = content.split("\n")
        save_to_spreadsheet(results_list)
        send_email(results_list)