#!/usr/bin/env python3
lines = open('app.py', 'r', encoding='utf-8').readlines()
for i in range(85, 95):
    print(f'{i+1}: {repr(lines[i])}')
