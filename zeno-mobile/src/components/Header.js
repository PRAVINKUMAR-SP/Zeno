import React from "react";
import { View, Text, StyleSheet, TouchableOpacity } from "react-native";
import { Theme } from "../theme";

export default function Header({ connectionStatus, deviceName, onOpenConnect }) {
  const isConnected = connectionStatus === "CONNECTED";
  const isConnecting = connectionStatus === "CONNECTING";

  let statusColor = Theme.RED;
  let statusText = "DISCONNECTED";

  if (isConnected) {
    statusColor = Theme.GREEN;
    statusText = "CONNECTED";
  } else if (isConnecting) {
    statusColor = Theme.AMBER;
    statusText = "PAIRING...";
  }

  return (
    <View style={styles.header}>
      {/* Brand Wordmark */}
      <View style={styles.brandContainer}>
        <Text style={styles.logoGlitch}>ZENO</Text>
        <View style={styles.onlineBadge}>
          <View style={[styles.dot, { backgroundColor: Theme.CYAN }]} />
          <Text style={styles.badgeText}>NEURAL AI</Text>
        </View>
      </View>

      {/* Connection & Wi-Fi Sync Pill */}
      <TouchableOpacity
        style={[styles.connectPill, isConnected && styles.connectPillActive]}
        onPress={onOpenConnect}
        activeOpacity={0.7}
      >
        <View style={[styles.statusDot, { backgroundColor: statusColor }]} />
        <Text style={styles.deviceLabel} numberOfLines={1}>
          {isConnected ? deviceName || "LAPTOP" : statusText}
        </Text>
        <Text style={styles.gearIcon}>⚡</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: Theme.BORDER_SUBTLE,
    backgroundColor: Theme.BG_PANEL,
  },
  brandContainer: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  logoGlitch: {
    fontSize: 22,
    fontWeight: "900",
    letterSpacing: 2.5,
    color: Theme.CYAN,
    textShadowColor: "rgba(0, 229, 255, 0.7)",
    textShadowOffset: { width: 0, height: 0 },
    textShadowRadius: 10,
  },
  onlineBadge: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "rgba(0, 229, 255, 0.1)",
    paddingHorizontal: 7,
    paddingVertical: 3,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "rgba(0, 229, 255, 0.3)",
    gap: 5,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  badgeText: {
    color: Theme.CYAN,
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1.2,
  },
  connectPill: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "rgba(255, 51, 102, 0.12)",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "rgba(255, 51, 102, 0.3)",
    gap: 6,
  },
  connectPillActive: {
    backgroundColor: "rgba(0, 255, 157, 0.12)",
    borderColor: "rgba(0, 255, 157, 0.4)",
  },
  statusDot: {
    width: 7,
    height: 7,
    borderRadius: 3.5,
  },
  deviceLabel: {
    color: Theme.TEXT_BRIGHT,
    fontSize: 11,
    fontWeight: "700",
    letterSpacing: 0.8,
    maxWidth: 95,
  },
  gearIcon: {
    fontSize: 11,
    color: Theme.CYAN,
  },
});
