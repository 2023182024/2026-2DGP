from pico2d import open_canvas, close_canvas
import game_framework

import menu_mode as start_mode  # [LEC19] 메뉴에서 시작한다.

open_canvas(1280, 1024)
game_framework.run(start_mode)
close_canvas()
