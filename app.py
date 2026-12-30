import os, re, json, concurrent.futures as cf
import requests
from bs4 import BeautifulSoup
from flask import Flask, request, Response

TAVILY = os.environ.get("TAVILY_API_KEY")
ORKEY = os.environ.get("OPENROUTER_API_KEY")
MODEL = "openrouter/free"
NUM_SITES = 12

app = Flask(__name__)

PAGE = """<!DOCTYPE html><html lang=\"hi\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>Fact Checker</title>
<style>body{font-family:sans-serif;background:#111;color:#eee;margin:0;padding:16px}textarea{width:100%;height:90px;font-size:16px;padding:8px;box-sizing:border-box}button{background:#7CFC00;border:0;padding:12px 18px;font-size:16px;border-radius:8px;margin:6px 6px 6px 0}.box{background:#222;padding:12px;border-radius:8px;margin-top:14px;white-space:pre-wrap}a{color:#7CFC00}</style></head><body>
<h1>Fact Checker</h1><p>Sawal likho ya mic dabao. Ye 10-12 websites check karega.</p>
<textarea id=\"q\"></textarea><br><button onclick=\"mic()\">Mic</button><button onclick=\"go()\">Check karo</button>
<div id=\"out\" class=\"box\" style=\"display:none\"></div>
<script>
function mic(){var R=window.SpeechRecognition||window.webkitSpeechRecognition;if(!R){alert('Mic nahi chalega, likh ke pucho');return}var r=new R();r.lang='hi-IN';r.onresult=function(e){document.getElementById('q').value=e.results[0][0].transcript};r.start()}
async function go(){var q=document.getElementById('q').value.trim();if(!q)return;var o=document.getElementById('out');o.style.display='block';o.textContent='Websites check ho rahi hain, 20-40 second lagenge...';
try{var r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({q:q})});var d=await r.json();var h=d.answer.replace(/</g,'&lt;')+'\\n\\nSites jo dekhi gayi:\\n';d.sites.forEach(function(s,i){h+=(i+1)+'. <a target=\"_blank\" href=\"'+s.url+'\">'+s.url+'</a>\\n'});o.innerHTML=h}catch(e){o.textContent='Error: '+e}}
</script></body></html>"""

def search(q):
    r = requests.post("https://api.tavily.com/search", json={"api_key": TAVILY, "query": q + " official website", "max_results": NUM_SITES, "search_depth": "basic"}, timeout=30)
    return [x["url"] for x in r.json().get("results", [])]

def fetch(url):
    try:
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        s = BeautifulSoup(r.text, "html.parser")
        for t in s(["script", "style", "nav", "footer"]):
            t.decompose()
        text = re.sub(r"\s+", " ", s.get_text(" ", strip=True))
        return {"url": url, "text": text[:2500]}
    except Exception:
        return None

def ask_ai(q, pages):
    ctx = "\n\n".join("[Site %d] %s\n%s" % (i + 1, p["url"], p["text"]) for i, p in enumerate(pages))
    prompt = ("Sawal: " + q + "\n\nNeeche alag-alag websites ka text hai. Sirf inhi ke aadhar par Hindi mein jawab do. Batao kaun si baat kitni sites par mili, aur jahan sites alag-alag kehti hain wahan saaf batao. Site number ka naam lo. Agar jawab pakka nahi hai to saaf bolo ki pakka nahi hai.\n\n" + ctx)
    r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers={"Authorization": "Bearer " + ORKEY}, json={"model": MODEL, "messages": [{"role": "user", "content": prompt}]}, timeout=90)
    return r.json()["choices"][0]["message"]["content"]

@app.route("/")
def home():
    return Response(PAGE, mimetype="text/html")

@app.route("/ask", methods=["POST"])
def ask():
    q = request.get_json()["q"]
    try:
        urls = search(q)
        with cf.ThreadPoolExecutor(max_workers=12) as ex:
            pages = [p for p in ex.map(fetch, urls) if p and len(p["text"]) > 200]
        if not pages:
            return json.dumps({"answer": "Koi website padh nahi payi.", "sites": []})
        ans = ask_ai(q, pages)
        return json.dumps({"answer": ans, "sites": pages})
    except Exception as e:
        return json.dumps({"answer": "Error: " + str(e), "sites": []})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
