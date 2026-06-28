import tkinter as tk
import json
import asyncio
import threading
import websockets
import os
import sys
import win32gui
import win32con

class FlowOverlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ShoutIt Free Flow")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "#f0f0f0")
        
        self.root.update()
        hwnd = win32gui.GetParent(self.root.winfo_id())
        if hwnd == 0: hwnd = self.root.winfo_id()
        
        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        # WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex_style | 0x08000000 | 0x00000080 | 0x00000008)
        
        # INCREASED HITBOX: 190x44 for better accessibility
        self.width = 190
        self.height = 44
        self.canvas = tk.Canvas(self.root, width=self.width, height=self.height, bg="#f0f0f0", highlightthickness=0)
        self.canvas.pack()
        
        # PRECISE UI ELEMENTS
        self.pill = self.canvas.create_rounded_rect(2, 2, self.width-2, self.height-2, 20, fill="white", outline="#eee", width=1)
        self.dot = self.canvas.create_oval(14, 18, 22, 26, fill="#ccc", outline="")
        self.label = self.canvas.create_text(105, 22, text="ShoutIt Free Flow", fill="black", font=("Outfit", 10, "bold"))
        
        # CLICK SENSITIVITY FIXES
        # We only bind to the canvas. Binding to 'root' as well was causing 
        # event bubbling, which triggered the toggle twice and caused 
        # recording to stop immediately.
        self.canvas.bind("<Button-1>", self.start_move)
        self.canvas.bind("<B1-Motion>", self.do_move)
        self.canvas.bind("<ButtonRelease-1>", self.on_click)
        
        self.last_status = "idle"
        self.is_dragging = False
        self.drag_threshold = 3 # PIXEL DEADZONE: Ignore movements smaller than this
        self.start_x = 0
        self.start_y = 0
        
        self.ws_connection = None
        threading.Thread(target=self.start_ws, daemon=True).start()

    def start_move(self, event):
        self.start_x = event.x
        self.start_y = event.y
        self.root_x = event.x
        self.root_y = event.y
        self.is_dragging = False

    def do_move(self, event):
        # Only switch to 'drag' mode if we've actually moved enough
        if abs(event.x - self.start_x) > self.drag_threshold or abs(event.y - self.start_y) > self.drag_threshold:
            self.is_dragging = True
            deltax = event.x - self.root_x
            deltay = event.y - self.root_y
            x = self.root.winfo_x() + deltax
            y = self.root.winfo_y() + deltay
            self.root.geometry(f"+{x}+{y}")

    def on_click(self, event):
        if not self.is_dragging:
            # INSTANT PREDICTIVE UI
            target_status = "recording" if self.last_status == "idle" else "processing"
            self._apply_ui(target_status)
            self.last_status = target_status
            
            if self.ws_connection:
                asyncio.run_coroutine_threadsafe(self.send_toggle(), self.loop)

    async def send_toggle(self):
        try:
            if not self.ws_connection:
                return
            # The click logic above already predicted the state
            if self.last_status == "recording":
                 await self.ws_connection.send(json.dumps({"type": "start_recording"}))
            else:
                 await self.ws_connection.send(json.dumps({"type": "stop_recording"}))
        except Exception as e:
            print(f"DEBUG: Overlay failed to send toggle: {e}")

    def start_ws(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self.ws_loop())

    async def ws_loop(self):
        retry_count = 0
        while True:
            try:
                async with websockets.connect("ws://localhost:8000/ws") as ws:
                    self.ws_connection = ws
                    retry_count = 0
                    while True:
                        msg = await ws.recv()
                        data = json.loads(msg)
                        if data.get("type") == "status":
                            # Deep sync from backend
                            status_val = data["value"]
                            if status_val != self.last_status:
                                self.update_ui(status_val)
            except Exception as e:
                self.ws_connection = None
                retry_count += 1
                print(f"DEBUG: Overlay WebSocket connection failed (attempt {retry_count}): {e}")
                if retry_count > 15: # 30 seconds of failure
                    print("DEBUG: Overlay giving up after too many reconnect failures.")
                    self.root.after(0, self.root.destroy)
                    return
                await asyncio.sleep(2)

    def update_ui(self, status):
        self.root.after(0, lambda: self._apply_ui(status))

    def _apply_ui(self, status):
        self.last_status = status
        if status == "recording":
            self.canvas.itemconfig(self.pill, fill="black", outline="black")
            self.canvas.itemconfig(self.dot, fill="#ff4d4d")
            self.canvas.itemconfig(self.label, text="Listening...", fill="white")
        elif status == "processing":
            self.canvas.itemconfig(self.pill, fill="white", outline="#eee")
            self.canvas.itemconfig(self.dot, fill="#ffd700")
            self.canvas.itemconfig(self.label, text="Polishing...", fill="black")
        elif status == "done":
            self.canvas.itemconfig(self.pill, fill="white", outline="#00ff00")
            self.canvas.itemconfig(self.dot, fill="#00ff00")
            self.canvas.itemconfig(self.label, text="Pasted!", fill="black")
        else:
            self.canvas.itemconfig(self.pill, fill="white", outline="#eee")
            self.canvas.itemconfig(self.dot, fill="#ccc")
            self.canvas.itemconfig(self.label, text="ShoutIt Free Flow", fill="black")
        
        # HARD FORCE REDRAW
        self.canvas.update_idletasks()
        self.canvas.update()

def _create_rounded_rect(self, x1, y1, x2, y2, radius, **kwargs):
    points = [x1+radius, y1, x1+radius, y1, x2-radius, y1, x2-radius, y1, x2, y1, x2, y1+radius, x2, y1+radius, x2, y2-radius, x2, y2-radius, x2, y2, x2-radius, y2, x2-radius, y2, x1+radius, y2, x1+radius, y2, x1, y2, x1, y2-radius, x1, y2-radius, x1, y1+radius, x1, y1+radius, x1, y1]
    return self.create_polygon(points, **kwargs, smooth=True)

tk.Canvas.create_rounded_rect = _create_rounded_rect

if __name__ == "__main__":
    app = FlowOverlay()
    sw = app.root.winfo_screenwidth()
    sh = app.root.winfo_screenheight()
    app.root.geometry(f"+{int(sw/2-95)}+{sh-100}")
    app.root.mainloop()
