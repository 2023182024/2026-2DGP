from pico2d import *
import game_world
import game_framework
import common


def handle_events():
    event_list = get_events()
    for event in event_list:
        if event.type == SDL_QUIT:
            game_framework.quit()
            return
        elif event.type == SDL_KEYDOWN and event.key == SDLK_ESCAPE:
            game_framework.quit()
        # [실습 4] S 키를 누르면 game_world.save() 를 불러서 현재 게임을 저장한다.
        # fill here
        else:
            common.boy.handle_event(event)


def init():
    # [LEC19] 게임 월드는 메뉴에서 만든다. (N: 새로 만들기 / L: 저장 파일에서 불러오기)
    pass


def pause():
    common.boy.pause()


def resume():
    pass


def finish():
    game_world.clear()
    common.boy = None


def update():
    game_world.update()
    game_world.handle_collisions()  # 모든 객체를 움직인 다음 충돌을 검사한다.


def render():
    clear_canvas()
    game_world.render()
    update_canvas()
