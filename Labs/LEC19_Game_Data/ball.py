import random

from pico2d import load_image, draw_rectangle, get_canvas_width, get_canvas_height

import game_world


class Ball:
    image = None

    def __init__(self, x=None, y=None):
        if Ball.image is None:
            Ball.image = load_image('ball21x21.png')
        # 위치를 주지 않으면 운동장 위 임의의 위치에 놓는다.
        self.x = x if x is not None else random.randint(100, get_canvas_width() - 100)
        self.y = y if y is not None else random.randint(100, get_canvas_height() - 100)
        self.radius = 10.5

    # [실습 4] __getstate__(self): 공은 위치(x, y)만 저장한다.
    # fill here

    # [실습 5] __setstate__(self, state): 저장해 둔 위치로 공을 다시 만든다.
    #   - 불러올 때는 __init__ 이 호출되지 않는다. 그래서 프로그램을 새로 켜서 바로 불러오면
    #     클래스 변수인 Ball.image 가 아직 None 이다. __init__ 을 직접 불러서 이미지를 읽게 한다.
    # fill here

    def update(self):
        pass  # 바닥에 놓여 있는 공은 움직이지 않는다.

    def draw(self):
        self.image.draw(self.x, self.y)
        draw_rectangle(*self.get_bb())

    # 바운딩 박스: (left, bottom, right, top)
    def get_bb(self):
        r = self.radius
        return self.x - r, self.y - r, self.x + r, self.y + r

    def handle_collision(self, group, other):
        match group:
            case 'boy:ball':
                game_world.remove_object(self)  # 소년이 공을 줍는다.
            case 'zombie:ball':
                game_world.remove_object(self)  # 좀비가 공을 줍는다.
