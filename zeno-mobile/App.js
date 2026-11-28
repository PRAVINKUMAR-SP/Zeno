import React, { useState, useEffect } from "react";
import {
  StyleSheet,
  View,
  SafeAreaView,
  StatusBar,
  Alert,
} from "react-native";
import { Theme } from "./src/theme";
import Header from "./src/components/Header";
import NeuralReactor from "./src/components/NeuralReactor";
import CommunicationsLog from "./src/components/CommunicationsLog";
import QuickActions from "./src/components/QuickActions";
import CommandBar from "./src/components/CommandBar";
import ConnectModal from "./src/components/ConnectModal";
import { ZenoSocket } from "./src/services/ZenoSocket";

export default function App() {
  const [connectionStatus, setConnectionStatus] = useState("DISCONNECTED");
  const [deviceName, setDeviceName] = useState("PRAVIN-LAPTOP");
  const [ip, setIp] = useState("192.168.29.178");
  const [port, setPort] = useState(8765);
  const [modalVisible, setModalVisible] = useState(false);
  const [assistantState, setAssistantState] = useState("LISTENING");
  
  const [messages, setMessages] = useState([
    {
      id: "init-1",
      sender: "SYS",
      text: "ZENO Mobile Gateway ready. Connect over Wi-Fi to control your laptop.",
      timestamp: "12:00:00",
    },
    {
      id: "init-2",
      sender: "ZENO",
      text: "I am online, sir. Tap 'Connect' or any quick action to operate your laptop.",
      timestamp: "12:00:01",
    },
  ]);

  useEffect(() => {
    // Subscribe to socket events
    const unsubscribe = ZenoSocket.subscribe((event, data) => {
      if (event === "status") {
        setConnectionStatus(data.status);
      } else if (event === "handshake") {
        setDeviceName(data.device_name || "ZENO PC");
        setMessages((prev) => [
          ...prev,
          {
            id: `msg-${Date.now()}`,
            sender: "SYS",
            text: `Paired successfully with ${data.device_name} (${data.ip})`,
            timestamp: new Date().toLocaleTimeString(),
          },
        ]);
      } else if (event === "log") {
        setMessages((prev) => [
          ...prev,
          {
            id: `msg-${Date.now()}-${Math.random()}`,
            sender: data.sender || "SYS",
            text: data.text,
            timestamp: data.timestamp || new Date().toLocaleTimeString(),
          },
        ]);
      } else if (event === "action_result") {
        if (data.result && data.result.msg) {
          setMessages((prev) => [
            ...prev,
            {
              id: `msg-${Date.now()}`,
              sender: "SYS",
              text: data.result.msg,
              timestamp: new Date().toLocaleTimeString(),
            },
          ]);
        }
      }
    });

    // Auto-connect on launch
    ZenoSocket.setEndpoint(ip, port);
    ZenoSocket.connect();

    return () => {
      unsubscribe();
      ZenoSocket.disconnect();
    };
  }, []);

  const handleConnect = (newIp, newPort) => {
    setIp(newIp);
    setPort(newPort);
    ZenoSocket.setEndpoint(newIp, newPort);
    ZenoSocket.connect();
  };

  const handleDisconnect = () => {
    ZenoSocket.disconnect();
  };

  const handleSendChat = (text) => {
    if (connectionStatus !== "CONNECTED") {
      setModalVisible(true);
      return;
    }
    // Optimistic local log
    setMessages((prev) => [
      ...prev,
      {
        id: `msg-${Date.now()}`,
        sender: "YOU",
        text: text,
        timestamp: new Date().toLocaleTimeString(),
      },
    ]);
    ZenoSocket.sendChat(text);
  };

  const handleAction = (actionName, payload = {}) => {
    if (connectionStatus !== "CONNECTED") {
      setModalVisible(true);
      return;
    }
    ZenoSocket.sendAction(actionName, payload);
  };

  const handleOpenWhatsApp = () => {
    handleAction("open_app", { app_name: "whatsapp" });
  };

  const handleMicPress = () => {
    if (connectionStatus !== "CONNECTED") {
      setModalVisible(true);
      return;
    }
    // Voice command prompt
    handleSendChat("Open WhatsApp on my laptop");
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle="light-content" backgroundColor={Theme.BG_ROOT} />
      <View style={styles.container}>
        {/* Top Header */}
        <Header
          connectionStatus={connectionStatus}
          deviceName={deviceName}
          onOpenConnect={() => setModalVisible(true)}
        />

        {/* Central Neural Voice Reactor */}
        <NeuralReactor
          state={assistantState}
          onPress={() => setModalVisible(true)}
        />

        {/* Quick Cross-Device Actions (Open WhatsApp, Music, Lock, Stats) */}
        <QuickActions onAction={handleAction} />

        {/* Real-time Communications Feed */}
        <CommunicationsLog messages={messages} />

        {/* Bottom Command Bar */}
        <CommandBar onSend={handleSendChat} onMicPress={handleMicPress} />

        {/* Device Connect & Wi-Fi Pairing Modal */}
        <ConnectModal
          visible={modalVisible}
          onClose={() => setModalVisible(false)}
          currentIp={ip}
          currentPort={port}
          connectionStatus={connectionStatus}
          deviceName={deviceName}
          onConnect={handleConnect}
          onDisconnect={handleDisconnect}
          onTestWhatsApp={handleOpenWhatsApp}
        />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: Theme.BG_ROOT,
  },
  container: {
    flex: 1,
    backgroundColor: Theme.BG_ROOT,
  },
});
