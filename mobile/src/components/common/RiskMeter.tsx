import React, {useEffect, useRef} from 'react';
import {View, Text, StyleSheet, Animated} from 'react-native';
import Svg, {Circle, G} from 'react-native-svg';
import {Colors, FontSize, Radius} from '../../theme';
import {useAppStore} from '../../store';
import {getRiskLevel} from '../../utils/formatters';

const AnimatedCircle = Animated.createAnimatedComponent(Circle);

interface RiskMeterProps {
  score: number; // 0 to 100
  size?: number;
  strokeWidth?: number;
}

export const RiskMeter: React.FC<RiskMeterProps> = ({
  score,
  size = 170,
  strokeWidth = 14,
}) => {
  const {theme} = useAppStore();
  const animatedValue = useRef(new Animated.Value(0)).current;

  const center = size / 2;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;

  const clampedScore = Math.min(100, Math.max(0, score));
  const riskInfo = getRiskLevel(clampedScore);

  useEffect(() => {
    Animated.timing(animatedValue, {
      toValue: clampedScore,
      duration: 1200,
      useNativeDriver: false,
    }).start();
  }, [clampedScore, animatedValue]);

  const strokeDashoffset = animatedValue.interpolate({
    inputRange: [0, 100],
    outputRange: [circumference, 0],
  });

  return (
    <View style={styles.container}>
      <View style={{width: size, height: size, alignItems: 'center', justifyContent: 'center'}}>
        <Svg width={size} height={size}>
          <G rotation="-90" origin={`${center}, ${center}`}>
            {/* Background Track */}
            <Circle
              cx={center}
              cy={center}
              r={radius}
              stroke={theme.dark ? Colors.gray800 : Colors.gray200}
              strokeWidth={strokeWidth}
              fill="transparent"
            />
            {/* Progress Stroke */}
            <AnimatedCircle
              cx={center}
              cy={center}
              r={radius}
              stroke={riskInfo.color}
              strokeWidth={strokeWidth}
              strokeDasharray={`${circumference} ${circumference}`}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              fill="transparent"
            />
          </G>
        </Svg>

        {/* Center Text */}
        <View style={styles.innerContent}>
          <Text style={[styles.percentage, {color: theme.colors.text}]}>
            {Math.round(clampedScore)}%
          </Text>
          <Text style={[styles.riskLabel, {color: theme.colors.textSecondary}]}>
            RISK SCORE
          </Text>
        </View>
      </View>

      {/* Status Badge */}
      <View
        style={[
          styles.badge,
          {
            backgroundColor:
              riskInfo.level === 'LOW'
                ? theme.colors.successLight
                : riskInfo.level === 'MEDIUM'
                ? theme.colors.warningLight
                : theme.colors.dangerLight,
          },
        ]}>
        <Text style={[styles.badgeText, {color: riskInfo.color}]}>
          {riskInfo.level === 'LOW'
            ? '✓ SAFE TO PROCEED'
            : riskInfo.level === 'MEDIUM'
            ? '⚠ SUSPICIOUS PAYMENT'
            : '⛔ HIGH RISK DETECTED'}
        </Text>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
    marginVertical: 12,
  },
  innerContent: {
    position: 'absolute',
    alignItems: 'center',
    justifyContent: 'center',
  },
  percentage: {
    fontSize: FontSize.xxxl,
    fontWeight: '800',
    letterSpacing: -0.5,
  },
  riskLabel: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginTop: 2,
  },
  badge: {
    marginTop: 14,
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: Radius.full,
  },
  badgeText: {
    fontSize: FontSize.xs,
    fontWeight: '800',
    letterSpacing: 0.5,
  },
});
