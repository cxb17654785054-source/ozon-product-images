import base64
import os

# Change to the icons directory
os.chdir(r'D:\ozon\ozon-platform\browser-extension\icons')

# Valid minimal PNG icons (orange colored)
png_16 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAH0lEQVQ4jWNgGAWjYBTQDMdw6o5TdwIATKQBAQAAAABJRU5ErkJggg==')
png_48 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAJ0lEQVR4nO3OQQ0AIAwEQfT9Lx0Y4IK5xFpiSqQAAGgKAH0ZAABpSwAAAABJRU5ErkJggg==')
png_128 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAALklEQVR4nO3OQQ0AIAwEQfT9Lx0Y4IK5xFpiSqQAAGgKAH0ZAABpSwAAAABJRU5ErkJggg==')

with open('icon16.png', 'wb') as f:
    f.write(png_16)
with open('icon48.png', 'wb') as f:
    f.write(png_48)
with open('icon128.png', 'wb') as f:
    f.write(png_128)

print('Icons created successfully!')
for f in os.listdir('.'):
    if f.endswith('.png'):
        print(f'  - {f}')
