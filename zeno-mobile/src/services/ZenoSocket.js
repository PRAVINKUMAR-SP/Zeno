/**
 * ZenoSocket Service
 * Connects the mobile app to the ZENO desktop running on local Wi-Fi.
 * Supports primary port 8765 and firewall fallback port 8001 with auto-reconnect.
 */
class ZenoSocketManager {
  constructor() {
    this.ws = null;
    this.ip = "192.168.29.178";
    this.port = 8765;
    this.fallbackPort = 8001;
    this.status = "DISCONNECTED"; // DISCONNECTED | CONNECTING | CONNECTED
    this.listeners = [];
    this.reconnectTimer = null;
    this.fallbackTimer = null;
    this.deviceName = "PRAVIN-LAPTOP";
    this.autoReconnect = true;
    this.isManualDisconnect = false;
  }

  setEndpoint(ip, port = 8765) {
    this.ip = ip ? ip.trim() : this.ip;
    this.port = Number(port) || 8765;
    this.disconnect(false);
    this.connect();
  }

  connect(forcePort = null) {
    this.isManualDisconnect = false;

    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const targetPort = forcePort || this.port;
    this.status = "CONNECTING";
    this._emit("status", { status: this.status, ip: this.ip, port: targetPort });

    const url = `ws://${this.ip}:${targetPort}`;
    console.log("[ZENO-MOBILE] Connecting to:", url);

    try {
      if (this.ws) {
        try { this.ws.close(); } catch (e) {}
        this.ws = null;
      }

      this.ws = new WebSocket(url);

      // Port fallback timer: if port 8765 doesn't connect in 3.5s, probe fallback port 8001
      if (!forcePort && targetPort === 8765) {
        if (this.fallbackTimer) clearTimeout(this.fallbackTimer);
        this.fallbackTimer = setTimeout(() => {
          if (this.status !== "CONNECTED") {
            console.log("[ZENO-MOBILE] Port 8765 timed out, trying firewall-whitelisted port 8001...");
            this.disconnect(false);
            this.connect(this.fallbackPort);
          }
        }, 3500);
      }

      this.ws.onopen = () => {
        console.log(`[ZENO-MOBILE] Connected to laptop on ${url}`);
        this.status = "CONNECTED";
        this.port = targetPort; // Save working port
        if (this.fallbackTimer) {
          clearTimeout(this.fallbackTimer);
          this.fallbackTimer = null;
        }
        if (this.reconnectTimer) {
          clearTimeout(this.reconnectTimer);
          this.reconnectTimer = null;
        }
        this._emit("status", { status: this.status, ip: this.ip, port: this.port });
      };

      this.ws.onmessage = (event) => {
        try {
          const packet = JSON.parse(event.data);
          if (packet.type === "handshake") {
            this.deviceName = packet.device_name || "ZENO PC";
            this._emit("handshake", packet);
          } else if (packet.type === "log") {
            this._emit("log", packet);
          } else if (packet.type === "action_result") {
            this._emit("action_result", packet);
          }
        } catch (err) {
          console.warn("[ZENO-MOBILE] Parse error:", err);
        }
      };

      this.ws.onclose = () => {
        console.log("[ZENO-MOBILE] Disconnected from laptop");
        this.status = "DISCONNECTED";
        this.ws = null;
        this._emit("status", { status: this.status, ip: this.ip, port: this.port });
        this._scheduleReconnect();
      };

      this.ws.onerror = (err) => {
        console.warn("[ZENO-MOBILE] WebSocket error:", err ? err.message : "Connection failed");
        this.status = "DISCONNECTED";
        this._emit("status", { status: this.status, error: err ? err.message : "Error", ip: this.ip, port: targetPort });
      };
    } catch (err) {
      this.status = "DISCONNECTED";
      this._emit("status", { status: this.status, error: err.message, ip: this.ip, port: targetPort });
      this._scheduleReconnect();
    }
  }

  _scheduleReconnect() {
    if (this.isManualDisconnect || !this.autoReconnect) return;
    if (this.reconnectTimer) return;

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      if (this.status !== "CONNECTED") {
        console.log("[ZENO-MOBILE] Auto-reconnecting to laptop...");
        this.connect();
      }
    }, 4000);
  }

  disconnect(manual = true) {
    if (manual) {
      this.isManualDisconnect = true;
    }
    if (this.fallbackTimer) {
      clearTimeout(this.fallbackTimer);
      this.fallbackTimer = null;
    }
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      try {
        this.ws.close();
      } catch (e) {}
      this.ws = null;
    }
    this.status = "DISCONNECTED";
    this._emit("status", { status: this.status });
  }

  sendAction(action, payload = {}) {
    if (this.status !== "CONNECTED" || !this.ws) {
      console.warn("[ZENO-MOBILE] Cannot send action: Not connected");
      return false;
    }
    const packet = {
      type: "action",
      action: action,
      payload: payload,
      timestamp: Date.now(),
    };
    try {
      this.ws.send(JSON.stringify(packet));
      return true;
    } catch (e) {
      return false;
    }
  }

  sendChat(text) {
    if (this.status !== "CONNECTED" || !this.ws) {
      console.warn("[ZENO-MOBILE] Cannot send chat: Not connected");
      return false;
    }
    const packet = {
      type: "chat",
      text: text,
      timestamp: Date.now(),
    };
    try {
      this.ws.send(JSON.stringify(packet));
      return true;
    } catch (e) {
      return false;
    }
  }

  subscribe(callback) {
    this.listeners.push(callback);
    return () => {
      this.listeners = this.listeners.filter((cb) => cb !== callback);
    };
  }

  _emit(event, data) {
    this.listeners.forEach((cb) => {
      try {
        cb(event, data);
      } catch (err) {
        console.error("[ZENO-MOBILE] Listener error:", err);
      }
    });
  }
}

export const ZenoSocket = new ZenoSocketManager();
