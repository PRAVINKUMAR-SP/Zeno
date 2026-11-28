import React, { useState } from "react";
import {
  Modal,
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ActivityIndicator,
} from "react-native";
import { Theme } from "../theme";

export default function ConnectModal({
  visible,
  onClose,
  currentIp,
  currentPort,
  connectionStatus,
  deviceName,
  onConnect,
  onDisconnect,
  onTestWhatsApp,
}) {
  const [ip, setIp] = useState(currentIp || "192.168.29.178");
  const [port, setPort] = useState(String(currentPort || 8765));

  const isConnected = connectionStatus === "CONNECTED";
  const isConnecting = connectionStatus === "CONNECTING";

  return (
    <Modal visible={visible} transparent animationType="fade">
      <View style={styles.overlay}>
        <View style={styles.modalCard}>
          {/* Header */}
          <View style={styles.modalHeader}>
            <View>
              <Text style={styles.title}>◈ WI-FI SYNC & PAIRING</Text>
              <Text style={styles.subTitle}>Nearby ZENO Device Connection</Text>
            </View>
            <TouchableOpacity onPress={onClose} style={styles.closeBtn}>
              <Text style={styles.closeText}>✕</Text>
            </TouchableOpacity>
          </View>

          {/* Connection Status Card */}
          <View style={[styles.statusBanner, isConnected && styles.statusBannerActive]}>
            <View style={styles.statusRow}>
              <View
                style={[
                  styles.statusIndicator,
                  { backgroundColor: isConnected ? Theme.GREEN : Theme.RED },
                ]}
              />
              <Text style={styles.statusTitle}>
                {isConnected
                  ? `PAIRED WITH ${deviceName || "LAPTOP"}`
                  : isConnecting
                  ? "PAIRING WITH LAPTOP..."
                  : "NOT CONNECTED"}
              </Text>
            </View>
            <Text style={styles.statusDescription}>
              {isConnected
                ? "Mobile controls are active. Commands will execute on your laptop."
                : "Ensure your phone and laptop are on the same Wi-Fi network."}
            </Text>
          </View>

          {/* Device IP Inputs */}
          <View style={styles.formSection}>
            <Text style={styles.inputLabel}>LAPTOP WI-FI IP ADDRESS</Text>
            <TextInput
              style={styles.input}
              value={ip}
              onChangeText={setIp}
              placeholder="e.g. 192.168.29.178"
              placeholderTextColor={Theme.TEXT_MUTED}
              keyboardType="numeric"
            />

            <Text style={styles.inputLabel}>GATEWAY PORT</Text>
            <View style={{ flexDirection: "row", gap: 8, marginBottom: 8 }}>
              <TouchableOpacity
                style={[
                  styles.portChip,
                  port === "8765" && styles.portChipActive,
                ]}
                onPress={() => setPort("8765")}
              >
                <Text
                  style={[
                    styles.portChipText,
                    port === "8765" && styles.portChipTextActive,
                  ]}
                >
                  8765 (Standard)
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[
                  styles.portChip,
                  port === "8001" && styles.portChipActive,
                ]}
                onPress={() => setPort("8001")}
              >
                <Text
                  style={[
                    styles.portChipText,
                    port === "8001" && styles.portChipTextActive,
                  ]}
                >
                  8001 (Firewall Safe)
                </Text>
              </TouchableOpacity>
            </View>
            <TextInput
              style={styles.input}
              value={port}
              onChangeText={setPort}
              placeholder="8765"
              placeholderTextColor={Theme.TEXT_MUTED}
              keyboardType="numeric"
            />
          </View>

          {/* Connect / Disconnect Action Buttons */}
          <View style={styles.actionRow}>
            {isConnected ? (
              <TouchableOpacity
                style={[styles.btn, styles.btnDisconnect]}
                onPress={onDisconnect}
              >
                <Text style={styles.btnDisconnectText}>DISCONNECT</Text>
              </TouchableOpacity>
            ) : (
              <TouchableOpacity
                style={[styles.btn, styles.btnConnect]}
                onPress={() => onConnect(ip, parseInt(port, 10))}
                disabled={isConnecting}
              >
                {isConnecting ? (
                  <ActivityIndicator color={Theme.BG_ROOT} />
                ) : (
                  <Text style={styles.btnConnectText}>CONNECT TO LAPTOP</Text>
                )}
              </TouchableOpacity>
            )}
          </View>

          {/* Direct Cross-Device Quick Test */}
          {isConnected && (
            <View style={styles.quickTestSection}>
              <Text style={styles.quickTestTitle}>ONE-CLICK LAPTOP TEST</Text>
              <TouchableOpacity
                style={styles.testBtn}
                onPress={onTestWhatsApp}
                activeOpacity={0.8}
              >
                <Text style={styles.testBtnIcon}>💬</Text>
                <Text style={styles.testBtnText}>Open WhatsApp on Laptop</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    backgroundColor: "rgba(3, 6, 12, 0.85)",
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
  },
  modalCard: {
    width: "100%",
    maxWidth: 380,
    backgroundColor: Theme.BG_PANEL,
    borderRadius: 16,
    borderWidth: 1.5,
    borderColor: Theme.CYAN,
    padding: 20,
    shadowColor: Theme.CYAN,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.6,
    shadowRadius: 18,
    elevation: 20,
  },
  modalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
    marginBottom: 16,
  },
  title: {
    color: Theme.CYAN,
    fontSize: 14,
    fontWeight: "900",
    letterSpacing: 1.5,
  },
  subTitle: {
    color: Theme.TEXT_MUTED,
    fontSize: 10.5,
    fontWeight: "700",
    marginTop: 2,
  },
  closeBtn: {
    padding: 4,
  },
  closeText: {
    color: Theme.TEXT_MUTED,
    fontSize: 18,
    fontWeight: "700",
  },
  statusBanner: {
    backgroundColor: "rgba(255, 51, 102, 0.12)",
    borderRadius: 10,
    padding: 12,
    borderWidth: 1,
    borderColor: "rgba(255, 51, 102, 0.3)",
    marginBottom: 16,
  },
  statusBannerActive: {
    backgroundColor: "rgba(0, 255, 157, 0.12)",
    borderColor: "rgba(0, 255, 157, 0.4)",
  },
  statusRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginBottom: 4,
  },
  statusIndicator: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  statusTitle: {
    color: Theme.TEXT_BRIGHT,
    fontSize: 11.5,
    fontWeight: "800",
    letterSpacing: 1,
  },
  statusDescription: {
    color: Theme.TEXT_MUTED,
    fontSize: 10.5,
    lineHeight: 15,
  },
  formSection: {
    gap: 6,
    marginBottom: 16,
  },
  inputLabel: {
    color: Theme.TEXT_MUTED,
    fontSize: 9.5,
    fontWeight: "800",
    letterSpacing: 1,
    marginTop: 6,
  },
  input: {
    backgroundColor: Theme.BG_CARD,
    borderWidth: 1,
    borderColor: Theme.BORDER_CARD,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 9,
    color: Theme.TEXT_WHITE,
    fontSize: 13,
  },
  actionRow: {
    marginTop: 6,
  },
  btn: {
    borderRadius: 22,
    paddingVertical: 12,
    alignItems: "center",
    justifyContent: "center",
  },
  btnConnect: {
    backgroundColor: Theme.CYAN,
  },
  btnConnectText: {
    color: Theme.BG_ROOT,
    fontSize: 12.5,
    fontWeight: "900",
    letterSpacing: 1.5,
  },
  btnDisconnect: {
    backgroundColor: "rgba(255, 51, 102, 0.15)",
    borderWidth: 1,
    borderColor: Theme.RED,
  },
  btnDisconnectText: {
    color: Theme.RED,
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  portChip: {
    flex: 1,
    paddingVertical: 7,
    paddingHorizontal: 8,
    borderRadius: 6,
    backgroundColor: Theme.BG_CARD,
    borderWidth: 1,
    borderColor: Theme.BORDER_CARD,
    alignItems: "center",
  },
  portChipActive: {
    borderColor: Theme.CYAN,
    backgroundColor: "rgba(0, 242, 254, 0.12)",
  },
  portChipText: {
    color: Theme.TEXT_MUTED,
    fontSize: 10.5,
    fontWeight: "700",
  },
  portChipTextActive: {
    color: Theme.CYAN,
  },
  quickTestSection: {
    marginTop: 18,
    paddingTop: 14,
    borderTopWidth: 1,
    borderTopColor: Theme.BORDER_SUBTLE,
  },
  quickTestTitle: {
    color: Theme.TEXT_MUTED,
    fontSize: 9.5,
    fontWeight: "800",
    letterSpacing: 1,
    marginBottom: 8,
  },
  testBtn: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: Theme.BG_CARD,
    borderWidth: 1,
    borderColor: Theme.CYAN,
    borderRadius: 10,
    paddingVertical: 10,
    paddingHorizontal: 12,
    gap: 8,
    justifyContent: "center",
  },
  testBtnIcon: {
    fontSize: 16,
  },
  testBtnText: {
    color: Theme.CYAN,
    fontSize: 12,
    fontWeight: "800",
    letterSpacing: 0.8,
  },
});
