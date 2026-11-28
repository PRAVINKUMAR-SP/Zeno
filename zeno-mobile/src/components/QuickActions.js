import React from "react";
import { View, Text, StyleSheet, TouchableOpacity, ScrollView } from "react-native";
import { Theme } from "../theme";

export default function QuickActions({ onAction }) {
  const actions = [
    { id: "whatsapp", label: "Open WhatsApp", icon: "💬", action: "open_app", payload: { app_name: "whatsapp" } },
    { id: "music", label: "Play Music", icon: "🎵", action: "play_youtube", payload: { query: "Rajinikanth hits" } },
    { id: "stats", label: "PC Stats", icon: "📊", action: "system_stats", payload: {} },
    { id: "lock", label: "Lock Laptop", icon: "🔒", action: "lock_pc", payload: {} },
    { id: "chrome", label: "Open Chrome", icon: "🌐", action: "open_app", payload: { app_name: "chrome" } },
  ];

  return (
    <View style={styles.container}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.scroll}>
        {actions.map((item) => (
          <TouchableOpacity
            key={item.id}
            style={styles.pill}
            activeOpacity={0.75}
            onPress={() => onAction(item.action, item.payload)}
          >
            <Text style={styles.icon}>{item.icon}</Text>
            <Text style={styles.label}>{item.label}</Text>
          </TouchableOpacity>
        ))}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingVertical: 6,
    paddingHorizontal: 10,
  },
  scroll: {
    gap: 8,
    paddingHorizontal: 4,
  },
  pill: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: Theme.BG_CARD,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: Theme.BORDER_CARD,
    gap: 6,
  },
  icon: {
    fontSize: 13,
  },
  label: {
    color: Theme.TEXT_BRIGHT,
    fontSize: 11.5,
    fontWeight: "700",
    letterSpacing: 0.5,
  },
});
