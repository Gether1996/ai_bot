import requests

TOKEN = "8252222349:AAGoTNfSnmTssfZ9DHuVMpdd_DwRmkfgmEg"
BASE_URL = f"https://api.telegram.org/bot{TOKEN}"

# Get updates
response = requests.get(f"{BASE_URL}/getUpdates")
updates = response.json()

print(f"📬 Updates count: {len(updates['result'])}")

if updates['result']:
    # Get last message
    last_update = updates['result'][-1]
    chat_id = last_update['message']['chat']['id']
    text = last_update['message'].get('text', '')
    
    print(f"💬 Last message: {text}")
    print(f"👤 Chat ID: {chat_id}")
    
    # Send response
    response = requests.post(f"{BASE_URL}/sendMessage", json={
        'chat_id': chat_id,
        'text': f'✅ BOT FUNGUJE!\n\nDostal som tvoju správu: "{text}"\n\n🎉 Token je správny a bot komunikuje!'
    })
    
    if response.json()['ok']:
        print("✅ Response sent successfully!")
    else:
        print(f"❌ Error: {response.json()}")
else:
    print("No messages found")
