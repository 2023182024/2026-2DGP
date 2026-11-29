import os

from pico2d import *
import game_framework
import game_world
import common
import play_mode

from ground import Ground
from boy import Boy
from ball import Ball
from zombie import Zombie

menu = None


def init():
    global menu
    menu = load_image('menu.png')


def finish():
    global menu
    menu = None


def pause():
    pass


def resume():
    pass


# [N] 새 게임: 게임 월드를 새로 만든다.
def create_new_world():
    game_world.add_object(Ground(), 0)

    # 운동장에 흩어져 있는 공 30개 (소년/좀비보다 먼저 추가해서 그들 아래에 그려지도록 한다)
    balls = [Ball() for _ in range(30)]
    game_world.add_objects(balls)

    common.boy = Boy()
    game_world.add_object(common.boy)
    game_world.add_collision_pair('boy:ball', common.boy, None)



    for ball in balls:
        game_world.add_collision_pair('boy:ball', None, ball)
        game_world.add_collision_pair('zombie:ball', None, ball)


def load_saved_world():
    pass


def handle_events():
    for event in get_events():
        if event.type == SDL_QUIT:
            game_framework.quit()
        elif event.type == SDL_KEYDOWN and event.key == SDLK_ESCAPE:
            game_framework.quit()
        elif event.type == SDL_KEYDOWN and event.key == SDLK_n:
            print('Create New World!')
            create_new_world()
            game_framework.change_mode(play_mode)
            return  # 모드를 바꿨으므로 남은 이벤트는 처리하지 않는다.
        elif event.type == SDL_KEYDOWN and event.key == SDLK_l:
            if not os.path.exists(game_world.SAVE_FILE):
                print('저장된 게임이 없습니다. N 으로 새 게임을 시작하세요.')
                continue
            print('Load Saved World!')
            load_saved_world()
            game_framework.change_mode(play_mode)
            return


def update():
    pass


def render():
    clear_canvas()
    menu.draw(get_canvas_width() // 2, get_canvas_height() // 2)
    update_canvas()
