import React, { useEffect, useRef } from "react";
import { View, Text, StyleSheet, Animated, TouchableOpacity } from "react-native";
import { Theme } from "../theme";

export default function NeuralReactor({ state = "LISTENING", onPress }) {
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const rotateAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    // Continuous breathing pulse
    Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, {
          toValue: 1.14,
          duration: 1600,
          useNativeDriver: true,
        }),
        Animated.timing(pulseAnim, {
          toValue: 1.0,
          duration: 1600,
          useNativeDriver: true,
        }),
      ])
    ).start();

    // Subtle rotation
    Animated.loop(
      Animated.timing(rotateAnim, {
        toValue: 1,
        duration: 18000,
        useNativeDriver: true,
      })
    ).start();
  }, []);

  const spin = rotateAnim.interpolate({
    inputRange: [0, 1],
    outputRange: ["0deg", "360deg"],
  });

  return (
    <View style={styles.container}>
      {/* Outer Hologram Container */}
      <TouchableOpacity activeOpacity={0.85} onPress={onPress} style={styles.orbWrapper}>
        {/* Rotating Outer Reticle */}
        <Animated.View
          style={[
            styles.outerRing,
            {
              transform: [{ rotate: spin }],
            },
          ]}
        />

        {/* Pulsing Core Sphere */}
        <Animated.View
          style={[
            styles.coreSphere,
            {
              transform: [{ scale: pulseAnim }],
            },
          ]}
        >
          <View style={styles.innerCore}>
            <Text style={styles.hudIcon}>◈</Text>
          </View>
        </Animated.View>
      </TouchableOpacity>

      {/* State Text & Mode Label */}
      <View style={styles.stateContainer}>
        <Text style={styles.stateLabel}>{state}</Text>
        <Text style={styles.subLabel}>WI-FI SYNC • TAP TO COMMAND</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 18,
  },
  orbWrapper: {
    width: 150,
    height: 150,
    alignItems: "center",
    justifyContent: "center",
  },
  outerRing: {
    position: "absolute",
    width: 148,
    height: 148,
    borderRadius: 74,
    borderWidth: 1.5,
    borderColor: "rgba(0, 229, 255, 0.45)",
    borderStyle: "dashed",
  },
  coreSphere: {
    width: 104,
    height: 104,
    borderRadius: 52,
    backgroundColor: "rgba(0, 102, 254, 0.22)",
    borderWidth: 2,
    borderColor: Theme.CYAN,
    alignItems: "center",
    justifyContent: "center",
    shadowColor: Theme.CYAN,
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.9,
    shadowRadius: 20,
    elevation: 12,
  },
  innerCore: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: "rgba(0, 229, 255, 0.28)",
    borderWidth: 1.5,
    borderColor: "#E6F4FF",
    alignItems: "center",
    justifyContent: "center",
  },
  hudIcon: {
    color: "#FFFFFF",
    fontSize: 26,
    textShadowColor: Theme.CYAN,
    textShadowRadius: 8,
  },
  stateContainer: {
    alignItems: "center",
    marginTop: 12,
    gap: 3,
  },
  stateLabel: {
    color: Theme.CYAN,
    fontSize: 13,
    fontWeight: "900",
    letterSpacing: 2.2,
  },
  subLabel: {
    color: Theme.TEXT_MUTED,
    fontSize: 9.5,
    fontWeight: "700",
    letterSpacing: 1.2,
  },
});
