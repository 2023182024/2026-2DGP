from pico2d import load_image, get_canvas_width, get_canvas_height


class Ground:
    def __init__(self):
        self.image = load_image('TUK_GROUND.png')

    # [실습 4] __getstate__(self): 운동장은 바뀌는 정보가 없으므로 저장할 것이 없다.
    #   - 주의: 빈 딕셔너리 {} 를 돌려주면 pickle 이 불러올 때 __setstate__ 를 호출하지 않는다.
    #           그러면 이미지가 없는 운동장이 만들어지므로, {'name': 'ground'} 처럼 비어 있지 않은 값을 돌려준다.
    # fill here

    # [실습 5] __setstate__(self, state): self.__init__() 을 불러서 이미지를 다시 읽어 온다.
    # fill here

    def update(self):
        pass

    def draw(self):
        self.image.draw(get_canvas_width() // 2, get_canvas_height() // 2)
