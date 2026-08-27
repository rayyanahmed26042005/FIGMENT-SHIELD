import {StyleSheet, Dimensions, Platform} from 'react-native';
import {Colors} from './colors';

const {width, height} = Dimensions.get('window');

export {Colors};

export const Spacing = {
  none: 0,
  xxs: 2,
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
  huge: 48,
} as const;

export const FontSize = {
  xxs: 10,
  xs: 11,
  sm: 13,
  md: 15,
  lg: 17,
  xl: 20,
  xxl: 24,
  xxxl: 30,
  hero: 38,
  display: 48,
} as const;

export const Radius = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 28,
  full: 9999,
} as const;

export interface ThemeColors {
  background: string;
  surface: string;
  surfaceVariant: string;
  surfaceSubtle: string;
  card: string;
  cardBorder: string;
  text: string;
  textSecondary: string;
  textTertiary: string;
  border: string;
  primary: string;
  primaryLight: string;
  primaryDark: string;
  primarySurface: string;
  success: string;
  successLight: string;
  warning: string;
  warningLight: string;
  danger: string;
  dangerLight: string;
  chipBg: string;
  inputBg: string;
  inputBorder: string;
  overlay: string;
  glass: string;
  tabBarBg: string;
  tabBarBorder: string;
  shimmer: string;
}

export interface AppTheme {
  dark: boolean;
  colors: ThemeColors;
}

export const lightTheme: AppTheme = {
  dark: false,
  colors: {
    background: Colors.gray50,
    surface: Colors.white,
    surfaceVariant: Colors.gray100,
    surfaceSubtle: '#F8FAFC',
    card: Colors.white,
    cardBorder: Colors.gray200,
    text: Colors.gray900,
    textSecondary: Colors.gray600,
    textTertiary: Colors.gray400,
    border: Colors.gray200,
    primary: Colors.primary,
    primaryLight: Colors.primaryLight,
    primaryDark: Colors.primaryDark,
    primarySurface: Colors.primarySurface,
    success: Colors.success,
    successLight: Colors.successLight,
    warning: Colors.warning,
    warningLight: Colors.warningLight,
    danger: Colors.danger,
    dangerLight: Colors.dangerLight,
    chipBg: Colors.gray100,
    inputBg: Colors.gray100,
    inputBorder: Colors.gray300,
    overlay: Colors.overlayLight,
    glass: Colors.glassLight,
    tabBarBg: Colors.white,
    tabBarBorder: Colors.gray200,
    shimmer: Colors.gray200,
  },
};

export const darkTheme: AppTheme = {
  dark: true,
  colors: {
    background: Colors.gray950,
    surface: Colors.gray900,
    surfaceVariant: Colors.gray800,
    surfaceSubtle: '#0F172A',
    card: Colors.gray900,
    cardBorder: Colors.gray800,
    text: Colors.white,
    textSecondary: Colors.gray400,
    textTertiary: Colors.gray500,
    border: Colors.gray800,
    primary: Colors.primaryLight,
    primaryLight: Colors.primaryLight,
    primaryDark: Colors.primary,
    primarySurface: '#241C4E',
    success: Colors.success,
    successLight: '#064E3B',
    warning: Colors.warning,
    warningLight: '#78350F',
    danger: Colors.danger,
    dangerLight: '#7F1D1D',
    chipBg: Colors.gray800,
    inputBg: Colors.gray800,
    inputBorder: Colors.gray700,
    overlay: Colors.overlayDark,
    glass: Colors.glassDark,
    tabBarBg: Colors.gray900,
    tabBarBorder: Colors.gray800,
    shimmer: Colors.gray700,
  },
};

export const Shadows = {
  sm: Platform.select({
    ios: {
      shadowColor: '#000',
      shadowOffset: {width: 0, height: 1},
      shadowOpacity: 0.05,
      shadowRadius: 2,
    },
    android: {elevation: 1},
    default: {},
  }),
  md: Platform.select({
    ios: {
      shadowColor: '#000',
      shadowOffset: {width: 0, height: 3},
      shadowOpacity: 0.08,
      shadowRadius: 6,
    },
    android: {elevation: 3},
    default: {},
  }),
  lg: Platform.select({
    ios: {
      shadowColor: '#000',
      shadowOffset: {width: 0, height: 6},
      shadowOpacity: 0.12,
      shadowRadius: 12,
    },
    android: {elevation: 6},
    default: {},
  }),
  glow: (color: string) =>
    Platform.select({
      ios: {
        shadowColor: color,
        shadowOffset: {width: 0, height: 4},
        shadowOpacity: 0.35,
        shadowRadius: 10,
      },
      android: {elevation: 8},
      default: {},
    }),
};

export const baseStyles = StyleSheet.create({
  flex1: {
    flex: 1,
  },
  screen: {
    flex: 1,
    paddingHorizontal: Spacing.lg,
  },
  card: {
    backgroundColor: Colors.white,
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    ...Shadows.md,
  },
  rowBetween: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  rowCenter: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  center: {
    alignItems: 'center',
    justifyContent: 'center',
  },
});

export const SCREEN_WIDTH = width;
export const SCREEN_HEIGHT = height;
export const CARD_WIDTH = width - Spacing.lg * 2;
