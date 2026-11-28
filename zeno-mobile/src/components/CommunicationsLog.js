import React, { useRef, useEffect } from "react";
import { View, Text, StyleSheet, FlatList } from "react-native";
import { Theme } from "../theme";

export default function CommunicationsLog({ messages = [] }) {
  const flatListRef = useRef(null);

  useEffect(() => {
    if (flatListRef.current && messages.length > 0) {
      setTimeout(() => {
        flatListRef.current?.scrollToEnd({ animated: true });
      }, 100);
    }
  }, [messages]);

  const renderItem = ({ item }) => {
    const isUser = item.sender === "YOU";
    const isSys = item.sender === "SYS";

    let badgeColor = Theme.CYAN;
    let badgeBg = "rgba(0, 229, 255, 0.12)";
    let borderLineColor = Theme.CYAN;

    if (isUser) {
      badgeColor = Theme.COBALT;
      badgeBg = "rgba(0, 102, 254, 0.18)";
      borderLineColor = Theme.BLUE_GLOW;
    } else if (isSys) {
      badgeColor = Theme.AMBER;
      badgeBg = "rgba(255, 176, 32, 0.12)";
      borderLineColor = Theme.AMBER;
    }

    return (
      <View style={[styles.card, { borderLeftColor: borderLineColor }]}>
        {/* Header: Sender Badge + Timestamp */}
        <View style={styles.cardHeader}>
          <View style={[styles.badge, { backgroundColor: badgeBg }]}>
            <Text style={[styles.badgeText, { color: badgeColor }]}>
              {isUser ? "► YOU" : isSys ? "● SYS" : "◆ ZENO"}
            </Text>
          </View>
          <Text style={styles.timestamp}>{item.timestamp || "12:00:00"}</Text>
        </View>

        {/* Message Content */}
        <Text style={styles.bodyText}>{item.text}</Text>
      </View>
    );
  };

  return (
    <View style={styles.container}>
      <View style={styles.panelHeader}>
        <Text style={styles.panelTitle}>▌ COMMUNICATIONS LOG</Text>
        <Text style={styles.panelSub}>LIVE STREAM</Text>
      </View>
      <FlatList
        ref={flatListRef}
        data={messages}
        keyExtractor={(item, index) => item.id || `msg-${index}`}
        renderItem={renderItem}
        contentContainerStyle={styles.listContent}
        showsVerticalScrollIndicator={false}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Theme.BG_PANEL,
    marginHorizontal: 12,
    marginVertical: 6,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: Theme.BORDER_SUBTLE,
    overflow: "hidden",
  },
  panelHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: Theme.BORDER_SUBTLE,
    backgroundColor: "rgba(11, 19, 32, 0.8)",
  },
  panelTitle: {
    color: Theme.CYAN,
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 1.5,
  },
  panelSub: {
    color: Theme.TEXT_MUTED,
    fontSize: 9,
    fontWeight: "800",
    letterSpacing: 1,
  },
  listContent: {
    padding: 12,
    gap: 10,
  },
  card: {
    backgroundColor: Theme.BG_CARD,
    borderRadius: 8,
    borderLeftWidth: 3.5,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: Theme.BORDER_CARD,
  },
  cardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 6,
  },
  badge: {
    paddingHorizontal: 7,
    paddingVertical: 2.5,
    borderRadius: 5,
  },
  badgeText: {
    fontSize: 9.5,
    fontWeight: "900",
    letterSpacing: 1,
  },
  timestamp: {
    fontSize: 9.5,
    color: Theme.TEXT_MUTED,
    fontWeight: "600",
    letterSpacing: 0.8,
  },
  bodyText: {
    fontSize: 13.5,
    color: Theme.TEXT_BRIGHT,
    lineHeight: 19,
    letterSpacing: 0.2,
  },
});
