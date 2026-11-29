import random
import math

from pico2d import load_image, load_font, draw_rectangle, get_canvas_width, get_canvas_height
import py_trees  # [1단계] 행동 트리 라이브러리 (블랙보드도 여기에 들어있다)

import game_framework
import game_world
import common  # [6단계] 소년(common.boy)의 위치를 알기 위해 사용

# 좀비 달리기 속력: km/h -> 픽셀/초
PIXEL_PER_METER = (10.0 / 0.3)  # 10 pixel 30 cm
RUN_SPEED_KMPH = 10.0  # Km / Hour
RUN_SPEED_MPM = (RUN_SPEED_KMPH * 1000.0 / 60.0)
RUN_SPEED_MPS = (RUN_SPEED_MPM / 60.0)
RUN_SPEED_PPS = (RUN_SPEED_MPS * PIXEL_PER_METER)

# 좀비 애니메이션 속도: 0.5초에 10프레임
TIME_PER_ACTION = 0.5
ACTION_PER_TIME = 1.0 / TIME_PER_ACTION
FRAMES_PER_ACTION = 10

# [6단계] 소년이 이 거리(7m) 안에 들어오면 쫓아간다.
CHASE_DISTANCE_PX = 7.0 * PIXEL_PER_METER  # 약 233 픽셀

ANIMATION_NAMES = ['Walk', 'Idle']


# [2단계] 리프 노드: 블랙보드의 목적지를 읽어서 좀비 내부의 목표 위치(tx, ty)로 설정한다.
# py_trees 의 노드는 py_trees.behaviour.Behaviour 를 상속해서 만든다.
class SetTargetLocation(py_trees.behaviour.Behaviour):
    def __init__(self, name, zombie):
        super().__init__(name)
        self.zombie = zombie  # 이 노드가 조종할 좀비
        # 노드도 자기 블랙보드 Client 를 붙이고, 'target' 키를 '읽기' 권한으로 등록한다.
        self.blackboard = self.attach_blackboard_client(name=name, namespace=zombie.bb_namespace)  # [LEC19] 좀비마다 자기 이름 공간
        self.blackboard.register_key(key='target', access=py_trees.common.Access.READ)

    # 노드가 실행(tick)될 때마다 호출된다. 결과 상태(Status)를 돌려줘야 한다.
    def update(self):
        self.zombie.tx, self.zombie.ty = self.blackboard.target  # 블랙보드 -> 좀비
        return py_trees.common.Status.SUCCESS  # 목표 설정은 한 번에 끝나므로 바로 성공


# [5단계] 리프 노드: 운동장 안의 임의의 위치를 골라 새 목적지로 정한다.
# 고른 위치를 블랙보드에 기록하고(화면의 칠판과 손가락 마커에 표시됨), 좀비의 목표 위치(tx, ty)로도 설정한다.
class SetRandomLocation(py_trees.behaviour.Behaviour):
    def __init__(self, name, zombie):
        super().__init__(name)
        self.zombie = zombie
        # 블랙보드에 새 목적지를 써야 하므로 'target' 키를 '쓰기' 권한으로 등록한다.
        self.blackboard = self.attach_blackboard_client(name=name, namespace=zombie.bb_namespace)  # [LEC19] 좀비마다 자기 이름 공간
        self.blackboard.register_key(key='target', access=py_trees.common.Access.WRITE)

    def update(self):
        # 화면 가장자리에서 100픽셀 안쪽의 임의의 위치
        x = random.randint(100, get_canvas_width() - 100)
        y = random.randint(100, get_canvas_height() - 100)
        self.blackboard.target = (x, y)              # 블랙보드에 기록
        self.zombie.tx, self.zombie.ty = x, y        # 좀비의 목표 위치로 설정
        return py_trees.common.Status.SUCCESS        # 위치를 고르는 일은 한 번에 끝나므로 바로 성공


# [3단계] 리프 노드: 좀비를 목표 위치(tx, ty)를 향해 조금씩 이동시킨다.
# 한 번의 tick 으로 끝나는 일이 아니므로, 가는 중에는 RUNNING, 도착하면 SUCCESS 를 돌려준다.
class MoveTo(py_trees.behaviour.Behaviour):
    def __init__(self, name, zombie, arrive_distance=10.0):
        super().__init__(name)
        self.zombie = zombie
        self.arrive_distance = arrive_distance  # 이 거리(픽셀) 안에 들어오면 도착으로 본다.

    def update(self):
        z = self.zombie
        dx, dy = z.tx - z.x, z.ty - z.y
        distance = math.hypot(dx, dy)

        if distance < self.arrive_distance:  # 도착
            z.state = 'Idle'
            return py_trees.common.Status.SUCCESS

        # 아직 도착 전: 목표 방향으로 이번 프레임만큼만 이동한다.
        z.state = 'Walk'
        z.dir = math.atan2(dy, dx)  # 이동 방향 (그릴 때 좌우 반전에 사용)
        step = min(distance, RUN_SPEED_PPS * game_framework.frame_time)  # 목표를 지나치지 않도록
        z.x += step * math.cos(z.dir)
        z.y += step * math.sin(z.dir)
        return py_trees.common.Status.RUNNING


# [6단계] 조건(판단) 노드: 소년이 가까이(CHASE_DISTANCE_PX 안에) 있는가?
# 조건 노드는 질문에 답만 한다. 있으면 SUCCESS, 없으면 FAILURE. (RUNNING 은 돌려주지 않는다)
class IsBoyNearby(py_trees.behaviour.Behaviour):
    def __init__(self, name, zombie, distance=CHASE_DISTANCE_PX):
        super().__init__(name)
        self.zombie = zombie
        self.distance = distance

    def update(self):
        boy = common.boy
        if math.hypot(boy.x - self.zombie.x, boy.y - self.zombie.y) < self.distance:
            return py_trees.common.Status.SUCCESS
        return py_trees.common.Status.FAILURE


# [6단계] 행동 노드: 소년에게 다가간다.
# 소년은 계속 움직이므로, 매 tick 마다 소년의 현재 위치를 목표 위치(tx, ty)로 다시 정한 뒤
# 3단계의 MoveTo 이동 코드를 그대로 사용한다. (MoveTo 를 상속)
class MoveToBoy(MoveTo):
    def __init__(self, name, zombie):
        super().__init__(name, zombie)
        # 지금 쫓는 소년의 위치를 블랙보드에 기록해서 화면의 칠판과 손가락 마커에 보이게 한다.
        self.blackboard = self.attach_blackboard_client(name=name, namespace=zombie.bb_namespace)  # [LEC19] 좀비마다 자기 이름 공간
        self.blackboard.register_key(key='target', access=py_trees.common.Access.WRITE)

    def update(self):
        boy = common.boy
        self.zombie.tx, self.zombie.ty = boy.x, boy.y
        self.blackboard.target = (int(boy.x), int(boy.y))
        return super().update()  # MoveTo 의 update(): 이동 중 RUNNING, 소년에게 닿으면 SUCCESS

    # 노드의 실행이 끝나거나 중간에 멈춰질 때 호출된다.
    # 소년이 멀어져서 조건 노드가 FAILURE 가 되면 이 노드는 INVALID 로 멈춰지므로, 제자리에 서게 한다.
    def terminate(self, new_status):
        if new_status == py_trees.common.Status.INVALID:
            self.zombie.state = 'Idle'


# [8단계] 리프 노드: 순찰 지점 목록에서 다음 지점을 골라 새 목적지로 정한다.
# 고른 지점을 블랙보드에 기록하고(칠판과 손가락 마커에 표시됨), 좀비의 목표 위치(tx, ty)로도 설정한다.
# 마지막 지점 다음에는 다시 첫 지점으로 돌아가므로 같은 경로를 계속 순찰하게 된다.
class SetPatrolLocation(py_trees.behaviour.Behaviour):
    def __init__(self, name, zombie):
        super().__init__(name)
        self.zombie = zombie
        self.blackboard = self.attach_blackboard_client(name=name, namespace=zombie.bb_namespace)  # [LEC19] 좀비마다 자기 이름 공간
        self.blackboard.register_key(key='target', access=py_trees.common.Access.WRITE)

    def update(self):
        z = self.zombie
        # [10단계] loc_no 는 '지금 가고 있는 지점'의 번호다.
        # 그 지점에 실제로 도착했을 때만 다음 번호로 넘어간다. (끝까지 가면 0번으로)
        # 추적 때문에 순찰이 중간에 끊겼다가 다시 시작되면, 아직 도착하지 못했으므로 가던 지점으로 다시 간다.
        # (8단계에서는 지점을 고르자마자 번호를 넘겨서, 끊기면 가던 지점을 건너뛰었다.)
        px, py = z.patrol_locations[z.loc_no]
        if math.hypot(px - z.x, py - z.y) < 10.0:  # MoveTo 의 도착 거리(10픽셀)와 같은 기준
            z.loc_no = (z.loc_no + 1) % len(z.patrol_locations)
        x, y = z.patrol_locations[z.loc_no]  # 이번에 갈 순찰 지점
        self.blackboard.target = (x, y)
        z.tx, z.ty = x, y
        return py_trees.common.Status.SUCCESS


class Zombie:
    images = None
    font = None
    marker_image = None  # [1단계] 블랙보드의 목적지를 가리키는 손가락 마커 이미지
    count = 0  # [LEC19] 지금까지 만든 좀비 수 (블랙보드 이름 공간을 서로 다르게 하는 데 사용)

    def load_images(self):
        if Zombie.images is None:
            Zombie.images = {
                name: [load_image(f'./zombie/{name} ({i}).png') for i in range(1, 11)]
                for name in ANIMATION_NAMES
            }
            Zombie.font = load_font('ENCR10B.TTF', 20)
            Zombie.marker_image = load_image('hand_arrow.png')

    # [LEC19] 이름(name), 위치(x, y), 크기(size), 처음 갈 순찰 지점 번호(loc_no)를 받는다.
    def __init__(self, name='Noname', x=None, y=None, size=1.0, loc_no=0):
        self.load_images()
        self.name, self.size = name, size
        # [LEC19] 좀비마다 다른 블랙보드 이름 공간. 이름이 같은 좀비가 있어도 목적지가 섞이지 않는다.
        Zombie.count += 1
        self.bb_namespace = f'zombie{Zombie.count}'
        self.x = x if x is not None else random.randint(100, get_canvas_width() - 100)
        self.y = y if y is not None else random.randint(100, get_canvas_height() - 100)
        self.dir = 0.0  # 이동 방향 (라디안)
        self.frame = random.randint(0, 9)
        self.state = 'Idle'
        self.ball_count = 0  # 주운 공의 개수

        # [2단계] 좀비 내부의 목표 위치: 처음에는 없음(None). SetTargetLocation 노드가 블랙보드를 보고 설정한다.
        self.tx, self.ty = None, None

        # [8단계] 순찰 지점 목록과 지금 가고 있는 지점의 번호 ([10단계] '다음에 갈' -> '지금 가고 있는')
        # 앞으로 갔다가 같은 길로 되돌아오도록 지점을 나열했다.
        self.patrol_locations = [(43, 274), (1118, 274), (1050, 494), (575, 804), (235, 991),
                                 (575, 804), (1050, 494), (1118, 274)]
        self.loc_no = loc_no % len(self.patrol_locations)  # [LEC19] 좀비마다 다른 지점부터 순찰한다.

        # [1단계] 블랙보드: 행동 트리의 노드들이 함께 읽고 쓰는 공용 메모장
        # 블랙보드에 직접 접근하지 않고, Client(접근 창구)를 만들어서 사용한다.
        self.blackboard = py_trees.blackboard.Client(name=self.name, namespace=self.bb_namespace)
        # 사용할 키를 미리 등록하고, 접근 권한을 정한다. (여기서는 '쓰기' 권한, 쓰기 권한이면 읽기도 된다)
        self.blackboard.register_key(key='target', access=py_trees.common.Access.WRITE)
        # 목적지를 블랙보드에 기록한다. 행동 트리가 새 목적지를 정하기 전까지는 지금 서 있는 자리로 해 둔다.
        self.blackboard.target = (int(self.x), int(self.y))
        # 블랙보드에 잘 기록되었는지 콘솔에서 확인한다.
        # print(py_trees.display.unicode_blackboard())  # [LEC19] 좀비가 여러 마리라 출력은 끈다.

        # [4단계] 노드를 하나씩 직접 실행하던 2, 3단계 코드 대신 행동 트리를 만든다.
        # [6단계] 이번에는 소년 추적 트리를 루트로 실행한다.
        #         돌아다니기 트리로 되돌리려면 self.build_behavior_tree() 를 호출하면 된다.
        # [7단계] 추적 트리와 돌아다니기 트리를 Selector 로 합친 트리를 루트로 실행한다.
        # [8단계] 이번에는 순찰 트리를 루트로 실행한다.
        #         추적 + 돌아다니기 트리로 되돌리려면 self.build_chase_or_wander_tree() 를 호출하면 된다.
        # [9단계] 추적 트리와 순찰 트리를 Selector 로 합친 트리를 루트로 실행한다.
        #         순찰 트리만 보려면 self.build_patrol_tree() 를 호출하면 된다.
        self.build_chase_or_patrol_tree()

    # [실습 4] __getstate__(self): 저장(pickle)할 때 호출된다. 저장이 필요한 정보만 딕셔너리로 돌려준다.
    #   - 저장할 것: name, x, y, size, ball_count, loc_no
    #   - 이미지, 블랙보드, 행동 트리 같은 것은 저장할 수 없고 저장할 필요도 없다. (불러올 때 새로 만든다)
    # fill here

    # [실습 5] __setstate__(self, state): 불러올(unpickle) 때 호출된다. 저장해 둔 정보(state)로 좀비를 다시 만든다.
    #   - self.__init__(이름, x, y, 크기, loc_no) 를 불러서 트리, 블랙보드 등을 새로 만든다.
    #   - __init__ 에서 0 이 되는 ball_count 는 저장해 둔 값으로 다시 넣는다.
    # fill here

    # [5단계] 행동 트리 구성
    #   Sequence 'Wander' (루트)
    #    ├─ SetRandomLocation : 임의의 위치를 골라 블랙보드와 좀비의 목표 위치(tx, ty)에 설정
    #    └─ MoveTo            : 목표 위치까지 이동
    # 도착해서 Sequence 가 SUCCESS 로 끝나면, 다음 tick 에 처음부터 다시 실행되므로
    # 새 임의의 위치를 고르고 또 이동한다. -> 운동장을 계속 돌아다닌다.
    def build_behavior_tree(self):
        set_random = SetRandomLocation('Set Random Location', self)  # [5단계] 노드 (SetTargetLocation 대신 사용)
        move_to = MoveTo('Move To', self)                            # [3단계] 노드

        # Sequence: 자식을 순서대로 실행하고, 모두 SUCCESS 여야 SUCCESS.
        # memory=True: 자식이 RUNNING 이면 다음 tick 에 처음부터가 아니라 그 자식부터 이어서 실행한다.
        #              (False 면 매 tick 마다 목표 설정부터 다시 하게 된다.)
        root = py_trees.composites.Sequence('Wander', memory=True, children=[set_random, move_to])

        self.bt = py_trees.trees.BehaviourTree(root)  # 루트 노드를 트리로 감싼다.
        self.bt_snapshot = ''  # 콘솔에 마지막으로 출력한 트리 상태

    # [6단계] 소년 추적 행동 트리 구성
    #   Sequence 'Chase' (루트)
    #    ├─ IsBoyNearby : 소년이 7m 안에 있는가?  (조건 노드)
    #    └─ MoveToBoy   : 소년에게 다가간다.       (행동 노드)
    # 조건이 SUCCESS 일 때만 다음 자식(MoveToBoy)이 실행된다. FAILURE 면 Sequence 도 바로 FAILURE.
    def build_chase_tree(self):
        is_boy_nearby = IsBoyNearby('Is Boy Nearby', self)
        move_to_boy = MoveToBoy('Move To Boy', self)

        # memory=False: 매 tick 마다 조건 노드부터 다시 검사한다.
        #   -> 쫓아가는 도중(MoveToBoy 가 RUNNING)에도 소년이 멀어지면 바로 추적을 멈춘다.
        #   (memory=True 라면 MoveToBoy 부터 이어서 실행하므로, 소년이 멀어져도 계속 쫓아간다.)
        root = py_trees.composites.Sequence('Chase', memory=False, children=[is_boy_nearby, move_to_boy])

        self.bt = py_trees.trees.BehaviourTree(root)
        self.bt_snapshot = ''

    # [7단계] 추적 + 돌아다니기 행동 트리 구성
    #   Selector 'Chase or Wander' (루트)
    #    ├─ Sequence 'Chase'  (memory=False)  ← 먼저 시도 (우선순위가 높다)
    #    │   ├─ IsBoyNearby
    #    │   └─ MoveToBoy
    #    └─ Sequence 'Wander' (memory=True)   ← Chase 가 FAILURE 일 때만 실행
    #        ├─ SetRandomLocation
    #        └─ MoveTo
    # Selector: 자식을 순서대로 시도해서, 처음으로 SUCCESS 나 RUNNING 을 돌려준 자식에서 멈춘다.
    #           모든 자식이 FAILURE 일 때만 FAILURE.
    #   -> 소년이 근처에 없으면 Chase 가 FAILURE 이므로 Wander 를 실행한다. (돌아다니기)
    #   -> 소년이 근처에 오면 Chase 가 RUNNING 이 되어 Wander 는 실행되지 않는다. (추적)
    def build_chase_or_wander_tree(self):
        chase = py_trees.composites.Sequence('Chase', memory=False, children=[
            IsBoyNearby('Is Boy Nearby', self),
            MoveToBoy('Move To Boy', self),
        ])
        wander = py_trees.composites.Sequence('Wander', memory=True, children=[
            SetRandomLocation('Set Random Location', self),
            MoveTo('Move To', self),
        ])

        # memory=False: 매 tick 마다 첫 번째 자식(Chase)부터 다시 시도한다.
        #   -> 돌아다니는 도중(Wander 가 RUNNING)에도 소년이 다가오면 바로 Chase 로 바뀐다.
        #      이때 실행 중이던 Wander 는 멈춰지고, 나중에 다시 실행되면 새 임의의 위치부터 고른다.
        root = py_trees.composites.Selector('Chase or Wander', memory=False, children=[chase, wander])

        self.bt = py_trees.trees.BehaviourTree(root)
        self.bt_snapshot = ''

    # [8단계] 순찰 행동 트리 구성
    #   Sequence 'Patrol' (루트)
    #    ├─ SetPatrolLocation : 다음 순찰 지점을 블랙보드와 좀비의 목표 위치(tx, ty)에 설정
    #    └─ MoveTo            : 목표 위치까지 이동
    # 5단계의 Wander 와 구조가 같고, 목적지를 고르는 노드만 바뀌었다. (임의의 위치 -> 정해진 순찰 지점)
    # 도착해서 Sequence 가 SUCCESS 로 끝나면 다음 tick 에 다음 순찰 지점을 고르고 또 이동한다.
    def build_patrol_tree(self):
        set_patrol = SetPatrolLocation('Set Patrol Location', self)
        move_to = MoveTo('Move To', self)

        # memory=True: 이동 중(MoveTo 가 RUNNING)에는 다음 지점을 고르지 않고 이동을 이어간다.
        root = py_trees.composites.Sequence('Patrol', memory=True, children=[set_patrol, move_to])

        self.bt = py_trees.trees.BehaviourTree(root)
        self.bt_snapshot = ''

    # [9단계] 추적 + 순찰 행동 트리 구성 (7단계의 Wander 자리에 Patrol 을 넣었다)
    #   Selector 'Chase or Patrol' (루트)
    #    ├─ Sequence 'Chase'  (memory=False)  ← 먼저 시도 (우선순위가 높다)
    #    │   ├─ IsBoyNearby
    #    │   └─ MoveToBoy
    #    └─ Sequence 'Patrol' (memory=True)   ← Chase 가 FAILURE 일 때만 실행
    #        ├─ SetPatrolLocation
    #        └─ MoveTo
    #   -> 평소에는 순찰 지점을 돌다가, 소년이 7m 안에 오면 쫓아간다. 소년이 멀어지면 다시 순찰한다.
    def build_chase_or_patrol_tree(self):
        chase = py_trees.composites.Sequence('Chase', memory=False, children=[
            IsBoyNearby('Is Boy Nearby', self),
            MoveToBoy('Move To Boy', self),
        ])
        patrol = py_trees.composites.Sequence('Patrol', memory=True, children=[
            SetPatrolLocation('Set Patrol Location', self),
            MoveTo('Move To', self),
        ])

        # memory=False: 매 tick 마다 Chase 부터 다시 시도한다. 순찰 도중에도 소년이 다가오면 바로 추적으로 바뀐다.
        root = py_trees.composites.Selector('Chase or Patrol', memory=False, children=[chase, patrol])

        self.bt = py_trees.trees.BehaviourTree(root)
        self.bt_snapshot = ''

    def update(self):
        dt = game_framework.frame_time
        self.frame = (self.frame + FRAMES_PER_ACTION * ACTION_PER_TIME * dt) % FRAMES_PER_ACTION
        # [4단계] 이동 노드를 직접 실행하던 3단계 코드 대신, 매 프레임 트리 전체를 한 번 실행(tick)한다.
        self.bt.tick()
        # 트리의 각 노드 상태를 콘솔에 출력한다. 매 프레임 출력하면 너무 많으므로 바뀔 때만 출력한다.
        snapshot = py_trees.display.unicode_tree(self.bt.root, show_status=True)
        if snapshot != self.bt_snapshot:
            # print(snapshot)  # [LEC19] 좀비가 여러 마리라 출력은 끈다.
            self.bt_snapshot = snapshot

    def draw(self):
        image = Zombie.images[self.state][int(self.frame)]
        if math.cos(self.dir) < 0:  # 왼쪽을 향하고 있으면 좌우 반전
            image.composite_draw(0, 'h', self.x, self.y, 100 * self.size, 100 * self.size)
        else:
            image.draw(self.x, self.y, 100 * self.size, 100 * self.size)
        # [LEC19] 이름과 주운 공의 개수를 표시한다.
        Zombie.font.draw(self.x - 40, self.y + 60 * self.size, f'{self.name} {self.ball_count}', (0, 0, 255))
        # [1단계] 블랙보드에 적힌 목적지를 항상 손가락 마커로 표시한다.
        # 손가락 끝(이미지의 왼쪽 위)이 목적지를 가리키도록 이미지 중심을 (+25, -25) 만큼 옮겨 그린다.
        bx, by = self.blackboard.target
        Zombie.marker_image.draw(bx + 25, by - 25)
        draw_rectangle(*self.get_bb())

    # 바운딩 박스: (left, bottom, right, top)
    def get_bb(self):
        r = 50 * self.size
        return self.x - r, self.y - r, self.x + r, self.y + r

    def handle_collision(self, group, other):
        if group == 'zombie:ball':
            self.ball_count += 1
