import os
from typing import Dict, List

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")
model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

if not api_key or api_key == "your_openai_api_key_here":
    raise RuntimeError("Add your OpenAI API key to the .env file.")

client = OpenAI(api_key=api_key)
app = FastAPI(title="OpenAI Chatbot API", version="1.0.0")

# In-memory conversation history, grouped by session ID.
# For production, replace this with Redis or a database.
sessions: Dict[str, List[dict]] = {}


class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=10000)
    session_id: str = Field(default="default", min_length=1, max_length=100)


class ChatResponse(BaseModel):
    response: str
    session_id: str


@app.get("/", response_class=HTMLResponse)
def chat_page():
    return """
    <!doctype html>
    <html lang="en">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>OpenAI Chatbot</title>
      <style>
        body { font-family: Arial, sans-serif; max-width: 760px; margin: 40px auto; padding: 0 16px; background: #f5f7fb; }
        h1 { color: #172033; }
        #messages { min-height: 340px; background: white; border: 1px solid #dfe3eb; border-radius: 12px; padding: 16px; overflow-y: auto; }
        .message { margin: 10px 0; padding: 10px 12px; border-radius: 10px; white-space: pre-wrap; }
        .user { background: #dcecff; margin-left: 15%; }
        .assistant { background: #edf0f5; margin-right: 15%; }
        form { display: flex; gap: 8px; margin-top: 12px; }
        input { flex: 1; padding: 12px; border: 1px solid #c8ced9; border-radius: 8px; font-size: 16px; }
        button { padding: 12px 18px; border: 0; border-radius: 8px; background: #1769e0; color: white; cursor: pointer; }
        button:disabled { opacity: .6; cursor: wait; }
        #status { min-height: 20px; color: #5b6475; margin-top: 8px; }
      </style>
    </head>
    <body>
      <h1>OpenAI Chatbot</h1>
      <div id="messages"></div>
      <form id="chat-form">
        <input id="prompt" autocomplete="off" placeholder="Enter your prompt..." required>
        <button id="send" type="submit">Send</button>
      </form>
      <div id="status" aria-live="polite"></div>
      <script>
        const form = document.getElementById('chat-form');
        const promptInput = document.getElementById('prompt');
        const messages = document.getElementById('messages');
        const status = document.getElementById('status');
        const sendButton = document.getElementById('send');
        const sessionId = crypto.randomUUID();

        function addMessage(text, role) {
          const item = document.createElement('div');
          item.className = `message ${role}`;
          item.textContent = text;
          messages.appendChild(item);
          messages.scrollTop = messages.scrollHeight;
        }

        form.addEventListener('submit', async (event) => {
          event.preventDefault();
          const prompt = promptInput.value.trim();
          if (!prompt) return;

          addMessage(prompt, 'user');
          promptInput.value = '';
          sendButton.disabled = true;
          status.textContent = 'Thinking...';

          try {
            const result = await fetch('/chat', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ prompt, session_id: sessionId })
            });
            const data = await result.json();
            if (!result.ok) throw new Error(data.detail || 'Request failed');
            addMessage(data.response, 'assistant');
            status.textContent = '';
          } catch (error) {
            status.textContent = `Error: ${error.message}`;
          } finally {
            sendButton.disabled = false;
            promptInput.focus();
          }
        });
      </script>
    </body>
    </html>
    """


@app.get("/health")
def health():
    return {"status": "ok", "model": model}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    history = sessions.setdefault(request.session_id, [])
    history.append({"role": "user", "content": request.prompt})

    try:
        result = client.responses.create(model=model, input=history)
        answer = result.output_text
        history.append({"role": "assistant", "content": answer})
        return ChatResponse(response=answer, session_id=request.session_id)
    except Exception as error:
        history.pop()
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.delete("/chat/{session_id}")
def clear_chat(session_id: str):
    sessions.pop(session_id, None)
    return {"message": "Conversation cleared", "session_id": session_id}
