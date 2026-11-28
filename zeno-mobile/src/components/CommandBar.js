import React, { useState } from "react";
import { View, TextInput, TouchableOpacity, Text, StyleSheet } from "react-native";
import { Theme } from "../theme";

export default function CommandBar({ onSend, onMicPress }) {
  const [text, setText] = useState("");

  const handleSend = () => {
    if (text.trim()) {
      onSend(text.trim());
      setText("");
    }
  };

  return (
    <View style={styles.container}>
      {/* Input Field */}
      <View style={styles.inputWrapper}>
        <Text style={styles.prefix}>›</Text>
        <TextInput
          style={styles.input}
          placeholder="Type a command or question..."
          placeholderTextColor={Theme.TEXT_MUTED}
          value={text}
          onChangeText={setText}
          onSubmitEditing={handleSend}
          returnKeyType="send"
        />
        {text.length > 0 && (
          <TouchableOpacity style={styles.sendBtn} onPress={handleSend}>
            <Text style={styles.sendIcon}>➤</Text>
          </TouchableOpacity>
        )}
      </View>

      {/* Voice Mic Button */}
      <TouchableOpacity
        style={styles.micBtn}
        activeOpacity={0.8}
        onPress={onMicPress}
      >
        <Text style={styles.micIcon}>🎙️</Text>
      </TouchableOpacity>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    paddingVertical: 10,
    backgroundColor: Theme.BG_PANEL,
    borderTopWidth: 1,
    borderTopColor: Theme.BORDER_SUBTLE,
    gap: 10,
  },
  inputWrapper: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: Theme.BG_CARD,
    borderRadius: 24,
    borderWidth: 1,
    borderColor: Theme.BORDER_CARD,
    paddingHorizontal: 14,
    paddingVertical: 6,
    height: 46,
  },
  prefix: {
    color: Theme.CYAN,
    fontSize: 16,
    fontWeight: "900",
    marginRight: 6,
  },
  input: {
    flex: 1,
    color: Theme.TEXT_WHITE,
    fontSize: 13.5,
  },
  sendBtn: {
    backgroundColor: Theme.CYAN,
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: "center",
    justifyContent: "center",
  },
  sendIcon: {
    color: Theme.BG_ROOT,
    fontSize: 12,
    fontWeight: "900",
  },
  micBtn: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: "rgba(0, 229, 255, 0.15)",
    borderWidth: 1.5,
    borderColor: Theme.CYAN,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: Theme.CYAN,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.8,
    shadowRadius: 10,
    elevation: 8,
  },
  micIcon: {
    fontSize: 18,
  },
});
