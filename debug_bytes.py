lines = open('app.py', 'rb').readlines()
for i in range(85, 95):
    print(f'{i+1}: {lines[i][-20:]}')  # Last 20 bytes to see line endings
