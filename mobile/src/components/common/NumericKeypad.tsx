import React from 'react';
import {View, Text, TouchableOpacity, StyleSheet} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, FontSize, Radius} from '../../theme';
import {BackspaceIcon} from './Icons';

interface NumericKeypadProps {
  onDigitPress: (digit: string) => void;
  onBackspacePress: () => void;
  onDotPress: () => void;
}

export const NumericKeypad: React.FC<NumericKeypadProps> = ({
  onDigitPress,
  onBackspacePress,
  onDotPress,
}) => {
  const {theme} = useAppStore();

  const keys = [
    ['1', '2', '3'],
    ['4', '5', '6'],
    ['7', '8', '9'],
    ['.', '0', 'backspace'],
  ];

  return (
    <View style={styles.keypad}>
      {keys.map((row, rowIndex) => (
        <View key={`row-${rowIndex}`} style={styles.row}>
          {row.map(key => {
            const isBackspace = key === 'backspace';
            const isDot = key === '.';

            return (
              <TouchableOpacity
                key={`key-${key}`}
                activeOpacity={0.6}
                onPress={() => {
                  if (isBackspace) {
                    onBackspacePress();
                  } else if (isDot) {
                    onDotPress();
                  } else {
                    onDigitPress(key);
                  }
                }}
                style={[
                  styles.keyButton,
                  {
                    backgroundColor: theme.dark
                      ? Colors.gray900
                      : Colors.white,
                  },
                ]}>
                {isBackspace ? (
                  <BackspaceIcon size={22} color={theme.colors.text} />
                ) : (
                  <Text style={[styles.keyText, {color: theme.colors.text}]}>
                    {key}
                  </Text>
                )}
              </TouchableOpacity>
            );
          })}
        </View>
      ))}
    </View>
  );
};

const styles = StyleSheet.create({
  keypad: {
    width: '100%',
    paddingHorizontal: 12,
    paddingBottom: 8,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginBottom: 10,
  },
  keyButton: {
    flex: 1,
    height: 54,
    marginHorizontal: 6,
    borderRadius: Radius.lg,
    alignItems: 'center',
    justifyContent: 'center',
    elevation: 1,
    shadowColor: '#000',
    shadowOffset: {width: 0, height: 1},
    shadowOpacity: 0.05,
    shadowRadius: 2,
  },
  keyText: {
    fontSize: FontSize.xxl,
    fontWeight: '600',
  },
});
