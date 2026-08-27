import React from 'react';
import {StyleSheet, Platform} from 'react-native';
import {createBottomTabNavigator} from '@react-navigation/bottom-tabs';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius} from '../theme';
import type {TabParamList} from '../types';
import {HomeScreen} from '../screens/HomeScreen';
import {QrScannerScreen} from '../screens/QrScannerScreen';
import {ActivityScreen} from '../screens/ActivityScreen';
import {ProfileScreen} from '../screens/ProfileScreen';
import {
  HomeIcon,
  QrCodeIcon,
  HistoryIcon,
  UserIcon,
} from '../components/common/Icons';

const Tab = createBottomTabNavigator<TabParamList>();

export const BottomTabNavigator: React.FC = () => {
  const {theme} = useAppStore();

  return (
    <Tab.Navigator
      initialRouteName="Home"
      screenOptions={{
        headerShown: false,
        tabBarShowLabel: true,
        tabBarActiveTintColor: theme.colors.primary,
        tabBarInactiveTintColor: theme.colors.textTertiary,
        tabBarStyle: {
          backgroundColor: theme.colors.tabBarBg,
          borderTopColor: theme.colors.tabBarBorder,
          borderTopWidth: 1,
          height: Platform.OS === 'android' ? 64 : 84,
          paddingBottom: Platform.OS === 'android' ? 8 : 24,
          paddingTop: 8,
          elevation: 8,
        },
        tabBarLabelStyle: {
          fontSize: FontSize.xxs,
          fontWeight: '700',
        },
      }}>
      <Tab.Screen
        name="Home"
        component={HomeScreen}
        options={{
          tabBarLabel: 'Home',
          tabBarIcon: ({color, size}) => <HomeIcon size={size || 22} color={color} />,
        }}
      />
      <Tab.Screen
        name="Scan"
        component={QrScannerScreen}
        options={{
          tabBarLabel: 'Scan QR',
          tabBarIcon: ({color, size}) => <QrCodeIcon size={size || 22} color={color} />,
        }}
      />
      <Tab.Screen
        name="Activity"
        component={ActivityScreen}
        options={{
          tabBarLabel: 'Activity',
          tabBarIcon: ({color, size}) => <HistoryIcon size={size || 22} color={color} />,
        }}
      />
      <Tab.Screen
        name="Profile"
        component={ProfileScreen}
        options={{
          tabBarLabel: 'Profile',
          tabBarIcon: ({color, size}) => <UserIcon size={size || 22} color={color} />,
        }}
      />
    </Tab.Navigator>
  );
};
