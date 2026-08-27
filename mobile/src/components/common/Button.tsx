import React, {useState, useRef} from 'react';
import {
  TouchableOpacity,
  Text,
  StyleSheet,
  ActivityIndicator,
  View,
  Animated,
  TouchableWithoutFeedback,
  GestureResponderEvent,
} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../../theme';

export interface ButtonProps {
  title: string;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'outline' | 'danger' | 'success';
  loading?: boolean;
  disabled?: boolean;
  icon?: React.ReactNode;
  style?: object;
  textStyle?: object;
  size?: 'sm' | 'md' | 'lg';
}

export const Button: React.FC<ButtonProps> = ({
  title,
  onPress,
  variant = 'primary',
  loading = false,
  disabled = false,
  icon,
  style,
  textStyle,
  size = 'md',
}) => {
  const {theme} = useAppStore();

  const getBackgroundColor = () => {
    if (disabled) return theme.dark ? Colors.gray800 : Colors.gray300;
    switch (variant) {
      case 'primary':
        return Colors.primary;
      case 'secondary':
        return theme.colors.surfaceVariant;
      case 'outline':
        return 'transparent';
      case 'danger':
        return Colors.danger;
      case 'success':
        return Colors.success;
      default:
        return Colors.primary;
    }
  };

  const getTextColor = () => {
    if (disabled) return theme.dark ? Colors.gray500 : Colors.gray500;
    switch (variant) {
      case 'primary':
      case 'danger':
      case 'success':
        return Colors.white;
      case 'secondary':
        return theme.colors.text;
      case 'outline':
        return Colors.primary;
      default:
        return Colors.white;
    }
  };

  const getBorderColor = () => {
    if (variant === 'outline') {
      return disabled ? Colors.gray300 : Colors.primary;
    }
    return 'transparent';
  };

  const paddingVertical = size === 'sm' ? Spacing.sm : size === 'lg' ? Spacing.lg : Spacing.md;

  return (
    <TouchableOpacity
      activeOpacity={0.8}
      onPress={onPress}
      disabled={disabled || loading}
      style={[
        styles.button,
        {
          backgroundColor: getBackgroundColor(),
          borderColor: getBorderColor(),
          borderWidth: variant === 'outline' ? 1.5 : 0,
          paddingVertical,
        },
        variant === 'primary' && !disabled ? Shadows.md : null,
        style,
      ]}>
      {loading ? (
        <ActivityIndicator color={getTextColor()} size="small" />
      ) : (
        <View style={styles.contentRow}>
          {icon && <View style={styles.iconContainer}>{icon}</View>}
          <Text style={[styles.buttonText, {color: getTextColor()}, textStyle]}>
            {title}
          </Text>
        </View>
      )}
    </TouchableOpacity>
  );
};

export interface HoldButtonProps {
  title: string;
  onHoldComplete: () => void;
  holdDurationMs?: number;
  disabled?: boolean;
}

/**
 * 2-Second Hold Button for proceeding despite BLOCK/High-Risk warnings
 */
export const HoldButton: React.FC<HoldButtonProps> = ({
  title,
  onHoldComplete,
  holdDurationMs = 2000,
  disabled = false,
}) => {
  const [holding, setHolding] = useState(false);
  const progress = useRef(new Animated.Value(0)).current;
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);

  const startHold = () => {
    if (disabled) return;
    setHolding(true);
    Animated.timing(progress, {
      toValue: 1,
      duration: holdDurationMs,
      useNativeDriver: false,
    }).start();

    timeoutRef.current = setTimeout(() => {
      setHolding(false);
      onHoldComplete();
      progress.setValue(0);
    }, holdDurationMs);
  };

  const cancelHold = () => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
    setHolding(false);
    Animated.timing(progress, {
      toValue: 0,
      duration: 200,
      useNativeDriver: false,
    }).start();
  };

  const progressWidth = progress.interpolate({
    inputRange: [0, 1],
    outputRange: ['0%', '100%'],
  });

  return (
    <TouchableWithoutFeedback
      onPressIn={startHold}
      onPressOut={cancelHold}
      disabled={disabled}>
      <View style={[styles.holdButtonContainer, disabled && styles.disabled]}>
        <Animated.View
          style={[
            styles.holdProgress,
            {
              width: progressWidth,
              backgroundColor: Colors.dangerDark,
            },
          ]}
        />
        <Text style={styles.holdText}>
          {holding ? 'Keep holding to override...' : `Hold 2s: ${title}`}
        </Text>
      </View>
    </TouchableWithoutFeedback>
  );
};

const styles = StyleSheet.create({
  button: {
    borderRadius: Radius.lg,
    paddingHorizontal: Spacing.xl,
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 52,
  },
  contentRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
  },
  iconContainer: {
    marginRight: Spacing.sm,
  },
  buttonText: {
    fontSize: FontSize.md,
    fontWeight: '700',
    textAlign: 'center',
  },
  holdButtonContainer: {
    height: 52,
    backgroundColor: Colors.danger,
    borderRadius: Radius.lg,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    position: 'relative',
    ...Shadows.md,
  },
  holdProgress: {
    position: 'absolute',
    left: 0,
    top: 0,
    bottom: 0,
  },
  holdText: {
    color: Colors.white,
    fontSize: FontSize.md,
    fontWeight: '700',
    zIndex: 2,
  },
  disabled: {
    opacity: 0.5,
  },
});
