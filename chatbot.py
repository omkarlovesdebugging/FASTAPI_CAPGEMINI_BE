import os
from typing import Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise RuntimeError("OPENAI_API_KEY is missing. Add it to the .env file.")

base_url = os.getenv("OPENAI_BASE_URL")
if not base_url:
    raise RuntimeError("OPENAI_BASE_URL is missing. Add it to the .env file.")

client = AsyncOpenAI(api_key=api_key, base_url=base_url.rstrip("/"))
app = FastAPI(title="OpenAI Chatbot")

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=10000)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)

HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenAI Chatbot</title><style>
*{box-sizing:border-box}body{margin:0;font:16px system-ui;background:#f4f6fb;color:#182033}.app{max-width:760px;margin:24px auto;background:#fff;border-radius:18px;box-shadow:0 12px 40px #18203318;overflow:hidden}header{padding:18px 22px;background:#172033;color:#fff}header h1{font-size:20px;margin:0}header small{opacity:.75}#chat{height:65vh;min-height:360px;overflow:auto;padding:20px;display:flex;flex-direction:column;gap:12px}.msg{max-width:82%;padding:11px 14px;border-radius:15px;white-space:pre-wrap;line-height:1.45}.user{align-self:flex-end;background:#2563eb;color:#fff;border-bottom-right-radius:4px}.assistant{align-self:flex-start;background:#edf1f7;border-bottom-left-radius:4px}form{display:flex;gap:10px;padding:14px;border-top:1px solid #e6e9ef}textarea{flex:1;resize:none;padding:11px;border:1px solid #cbd2df;border-radius:10px;font:inherit}button{border:0;border-radius:10px;background:#2563eb;color:#fff;padding:0 20px;font-weight:650;cursor:pointer}button:disabled{opacity:.55}.error{color:#b42318;padding:0 16px 12px}
</style></head><body><div class="app"><header><h1>OpenAI Chatbot</h1><small>FastAPI + OpenAI Responses API</small></header><main id="chat"><div class="msg assistant">Hello! How can I help you?</div></main><div id="error" class="error" role="alert"></div><form id="form"><textarea id="input" rows="2" maxlength="10000" placeholder="Type a message..." required></textarea><button id="send" type="submit">Send</button></form></div>
<script>
const chat=document.querySelector('#chat'),form=document.querySelector('#form'),input=document.querySelector('#input'),send=document.querySelector('#send'),error=document.querySelector('#error');
function add(role,text){const d=document.createElement('div');d.className='msg '+role;d.textContent=text;chat.appendChild(d);chat.scrollTop=chat.scrollHeight}
form.addEventListener('submit',async e=>{e.preventDefault();const text=input.value.trim();if(!text)return;error.textContent='';add('user',text);input.value='';send.disabled=true;try{const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text})});const data=await r.json();if(!r.ok)throw new Error(data.detail||'Request failed');add('assistant',data.reply)}catch(err){error.textContent=err.message}finally{send.disabled=false;input.focus()}});
input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();form.requestSubmit()}})
</script></body></html>'''

@app.get("/", response_class=HTMLResponse)
async def home():
    return HTML

@app.post("/chat")
async def chat(request: ChatRequest):
    try:
        response = await client.responses.create(
            model=os.getenv("OPENAI_MODEL", "google.gemma-4-e2b"),
            instructions="You are a helpful, concise assistant.",
            input=request.message,
        )
        reply = response.output_text.strip()
        if not reply:
            raise HTTPException(status_code=502, detail="The model returned an empty response.")
        return {"reply": reply}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"OpenAI request failed: {exc}") from exc

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
