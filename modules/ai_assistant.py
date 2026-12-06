import threading
import requests
from PyQt6.QtCore import QObject, pyqtSignal


class NotchAIAssistant(QObject):
    response_ready = pyqtSignal(str)

    def __init__(self, config: dict):
        super().__init__()
        self.cfg = config.get("ai", {})

    def update_config(self, config: dict):
        self.cfg = config.get("ai", {})

    def ask(self, prompt: str):
        threading.Thread(target=self._worker, args=(prompt,), daemon=True).start()

    def _call_gemini(self, api_key: str, model: str, text_prompt: str):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": text_prompt}]}]
        }
        res = requests.post(url, json=payload, timeout=30)
        try:
            data = res.json()
        except Exception:
            return None, f"HTTP {res.status_code}: {res.text[:140]}"

        if "candidates" in data and data["candidates"]:
            parts = data["candidates"][0].get("content", {}).get("parts", [])
            if parts and "text" in parts[0]:
                return parts[0]["text"].strip(), None

        err_msg = data.get("error", {}).get("message") or str(data)[:160]
        return None, err_msg

    def _call_openai_compat(self, base_url: str, api_key: str, model: str, prompt: str, sys_prompt: str):
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        messages = []
        if sys_prompt:
            messages.append({"role": "system", "content": sys_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
        }
        res = requests.post(base_url, headers=headers, json=payload, timeout=30)
        try:
            data = res.json()
        except Exception:
            return None, f"HTTP {res.status_code}: {res.text[:140]}"

        if "choices" in data and data["choices"]:
            msg = data["choices"][0].get("message", {}).get("content", "")
            if msg:
                return msg.strip(), None

        err_obj = data.get("error")
        if isinstance(err_obj, dict):
            err_msg = err_obj.get("message") or str(err_obj)[:160]
        else:
            err_msg = str(err_obj or data)[:160]
        return None, err_msg

    def _call_claude(self, api_key: str, model: str, prompt: str, sys_prompt: str):
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}],
        }
        if sys_prompt:
            payload["system"] = sys_prompt

        res = requests.post(url, headers=headers, json=payload, timeout=30)
        try:
            data = res.json()
        except Exception:
            return None, f"HTTP {res.status_code}: {res.text[:140]}"

        if "content" in data and isinstance(data["content"], list) and data["content"]:
            texts = [blk.get("text", "") for blk in data["content"] if blk.get("type") == "text"]
            joined = "".join(texts).strip()
            if joined:
                return joined, None

        err_obj = data.get("error")
        if isinstance(err_obj, dict):
            err_msg = err_obj.get("message") or str(err_obj)[:160]
        else:
            err_msg = str(err_obj or data)[:160]
        return None, err_msg

    def _worker(self, prompt: str):
        provider = (self.cfg.get("provider") or "gemini").lower()
        sys_prompt = (self.cfg.get("system_prompt") or "").strip()
        api_key = (self.cfg.get("api_key") or "").strip()

        try:
            if provider == "ollama":
                url = self.cfg.get("ollama_url", "http://localhost:11434/api/generate")
                model = self.cfg.get("model") or "llama3.2"
                full_p = f"{sys_prompt}\n\nUser: {prompt}" if sys_prompt else prompt
                payload = {"model": model, "prompt": full_p, "stream": False}
                res = requests.post(url, json=payload, timeout=30)
                data = res.json()
                self.response_ready.emit(data.get("response", "Tidak ada respons dari Ollama.").strip())
                return

            if not api_key:
                self.response_ready.emit(f"API Key ({provider.upper()}) belum diisi. Buka Control Center untuk mengatur.")
                return

            if provider == "gemini":
                model = (self.cfg.get("model") or "gemini-2.5-flash").strip()
                full_p = f"{sys_prompt}\n\nPertanyaan: {prompt}" if sys_prompt else prompt
                text, err = self._call_gemini(api_key, model, full_p)
                if text is not None:
                    self.response_ready.emit(text)
                    return
                if model != "gemini-2.5-flash" and ("not found" in err.lower() or "supported" in err.lower()):
                    text2, err2 = self._call_gemini(api_key, "gemini-2.5-flash", full_p)
                    if text2 is not None:
                        self.response_ready.emit(text2)
                        return
                    err = err2
                self.response_ready.emit(f"Gagal Gemini ({model}): {err}")

            elif provider == "openai":
                model = (self.cfg.get("model") or "gpt-5").strip()
                text, err = self._call_openai_compat(
                    "https://api.openai.com/v1/chat/completions", api_key, model, prompt, sys_prompt
                )
                self.response_ready.emit(text if text is not None else f"Gagal OpenAI ({model}): {err}")

            elif provider == "claude":
                model = (self.cfg.get("model") or "claude-sonnet-4-6").strip()
                text, err = self._call_claude(api_key, model, prompt, sys_prompt)
                self.response_ready.emit(text if text is not None else f"Gagal Claude ({model}): {err}")

            elif provider == "grok":
                model = (self.cfg.get("model") or "grok-4").strip()
                text, err = self._call_openai_compat(
                    "https://api.x.ai/v1/chat/completions", api_key, model, prompt, sys_prompt
                )
                self.response_ready.emit(text if text is not None else f"Gagal Grok ({model}): {err}")

            elif provider == "deepseek":
                model = (self.cfg.get("model") or "deepseek-chat").strip()
                text, err = self._call_openai_compat(
                    "https://api.deepseek.com/chat/completions", api_key, model, prompt, sys_prompt
                )
                self.response_ready.emit(text if text is not None else f"Gagal DeepSeek ({model}): {err}")

            else:
                self.response_ready.emit(f"Provider AI '{provider}' belum dikenali.")
        except Exception as e:
            self.response_ready.emit(f"Error AI: {str(e)[:140]}")
