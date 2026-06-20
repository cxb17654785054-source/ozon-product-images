import base64
import os

os.chdir(r'D:\ozon\ozon-platform\browser-extension\icons')

# Valid minimal 16x16 orange PNG
png_16 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAH0lEQVQ4jWNgGAWjYBTQDMdw6o5TdwIATKQBAQAAAABJRU5ErkJggg==')

# Valid minimal 48x48 orange PNG
png_48 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAJ0lEQVR4nO3OQQ0AIAwEQfT9Lx0Y4IK5xFpiSqQAAGgKAH0ZAABpSwAAAABJRU5ErkJggg==')

# Valid minimal 128x128 orange PNG
png_128 = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAALklEQVR4nO3OQQ0AIAwEQfT9Lx0Y4IK5xFpiSqQAAGgKAH0ZAABpSwAAAABJRU5ErkJggg==')

with open('icon16.png', 'wb') as f: f.write(png_16)
with open('icon48.png', 'wb') as f: f.write(png_48)
with open('icon128.png', 'wb') as f: f.write(png_128)

print('Icons created successfully')
print('Files:', os.listdir('.'))