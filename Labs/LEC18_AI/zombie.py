import random
import math

from pico2d import load_image, load_font, draw_rectangle, get_canvas_width, get_canvas_height
import py_trees

import game_framework
import game_world
import common
from ball import Ball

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

ANIMATION_NAMES = ['Walk', 'Idle']
TARGET_KEY = 'zombie_target'
BOY_DETECTION_DISTANCE = 250.0
BALL_DETECTION_DISTANCE = 200.0


class SetBoyTargetIfNear(py_trees.behaviour.Behaviour):
    """Set the blackboard target to the boy when the zombie is stronger."""

    def __init__(self, zombie, blackboard):
        super().__init__(name='Boy Nearby? Set Boy Target')
        self.zombie = zombie
        self.blackboard = blackboard

    def update(self):
        boy = common.boy
        if boy is None:
            return py_trees.common.Status.FAILURE

        distance = math.hypot(boy.x - self.zombie.x, boy.y - self.zombie.y)
        if distance > BOY_DETECTION_DISTANCE or self.zombie.ball_count <= boy.ball_count:
            return py_trees.common.Status.FAILURE

        self.blackboard.set(TARGET_KEY, (boy.x, boy.y))
        self.zombie.target_mode = 'boy'
        return py_trees.common.Status.SUCCESS


class SetFleeTargetIfOutnumbered(py_trees.behaviour.Behaviour):
    """Set a target away from the boy when the zombie has fewer balls."""

    def __init__(self, zombie, blackboard):
        super().__init__(name='Outnumbered? Flee From Boy')
        self.zombie = zombie
        self.blackboard = blackboard

    def update(self):
        boy = common.boy
        if boy is None:
            return py_trees.common.Status.FAILURE

        dx = self.zombie.x - boy.x
        dy = self.zombie.y - boy.y
        distance = math.hypot(dx, dy)
        if distance > BOY_DETECTION_DISTANCE or self.zombie.ball_count >= boy.ball_count:
            return py_trees.common.Status.FAILURE

        if distance == 0:
            angle = random.uniform(0.0, math.tau)
            dx, dy = math.cos(angle), math.sin(angle)
        else:
            dx, dy = dx / distance, dy / distance

        flee_distance = BOY_DETECTION_DISTANCE
        margin = 75
        target = (
            max(margin, min(get_canvas_width() - margin, self.zombie.x + dx * flee_distance)),
            max(margin, min(get_canvas_height() - margin, self.zombie.y + dy * flee_distance)),
        )
        self.blackboard.set(TARGET_KEY, target)
        self.zombie.target_mode = 'flee'
        return py_trees.common.Status.SUCCESS


class SetRandomTarget(py_trees.behaviour.Behaviour):
    """Choose a random blackboard target after the previous target is reached."""

    def __init__(self, zombie, blackboard):
        super().__init__(name='Set Random Target')
        self.zombie = zombie
        self.blackboard = blackboard

    def update(self):
        if self.zombie.target_mode != 'random':
            margin = 75
            target = (
                random.randint(margin, get_canvas_width() - margin),
                random.randint(margin, get_canvas_height() - margin),
            )
            self.blackboard.set(TARGET_KEY, target)
            self.zombie.target_mode = 'random'
        return py_trees.common.Status.SUCCESS


class SetBallTargetIfNear(py_trees.behaviour.Behaviour):
    """Set the blackboard target to the nearest nearby ball."""

    def __init__(self, zombie, blackboard):
        super().__init__(name='Ball Nearby? Set Ball Target')
        self.zombie = zombie
        self.blackboard = blackboard

    def update(self):
        nearby_balls = [
            obj for obj in game_world.world[1]
            if isinstance(obj, Ball)
            and math.hypot(obj.x - self.zombie.x, obj.y - self.zombie.y) <= BALL_DETECTION_DISTANCE
        ]
        if not nearby_balls:
            return py_trees.common.Status.FAILURE

        ball = min(
            nearby_balls,
            key=lambda obj: math.hypot(obj.x - self.zombie.x, obj.y - self.zombie.y),
        )
        self.blackboard.set(TARGET_KEY, (ball.x, ball.y))
        self.zombie.target_mode = 'ball'
        return py_trees.common.Status.SUCCESS


class SetTargetFromBlackboard(py_trees.behaviour.Behaviour):
    """Read the target position from the blackboard and apply it to the zombie."""

    def __init__(self, zombie, blackboard):
        super().__init__(name='Set Target From Blackboard')
        self.zombie = zombie
        self.blackboard = blackboard

    def update(self):
        target = self.blackboard.get(TARGET_KEY)
        if target is None:
            return py_trees.common.Status.FAILURE

        target = tuple(target)
        if target != self.zombie.last_target:
            print(f'Zombie target: ({target[0]}, {target[1]})')
            self.zombie.last_target = target

        self.zombie.tx, self.zombie.ty = target
        return py_trees.common.Status.SUCCESS


class MoveToTarget(py_trees.behaviour.Behaviour):
    """Move the zombie toward its target until it arrives."""

    def __init__(self, zombie):
        super().__init__(name='Move To Target')
        self.zombie = zombie

    def update(self):
        zombie = self.zombie
        dx = zombie.tx - zombie.x
        dy = zombie.ty - zombie.y
        distance = math.hypot(dx, dy)

        if distance <= zombie.arrival_distance:
            zombie.x, zombie.y = zombie.tx, zombie.ty
            zombie.speed = 0.0
            zombie.state = 'Idle'
            if zombie.target_mode in ('random', 'flee', 'ball'):
                zombie.target_mode = None
            return py_trees.common.Status.SUCCESS

        zombie.dir = math.atan2(dy, dx)
        zombie.speed = RUN_SPEED_PPS
        zombie.state = 'Walk'

        step = min(zombie.speed * game_framework.frame_time, distance)
        zombie.x += math.cos(zombie.dir) * step
        zombie.y += math.sin(zombie.dir) * step
        return py_trees.common.Status.RUNNING


class Zombie:
    images = None
    font = None
    marker_image = None

    def load_images(self):
        if Zombie.images is None:
            Zombie.images = {
                name: [load_image(f'./zombie/{name} ({i}).png') for i in range(1, 11)]
                for name in ANIMATION_NAMES
            }
            Zombie.font = load_font('ENCR10B.TTF', 40)
            Zombie.marker_image = load_image('hand_arrow.png')

    def __init__(self, x=None, y=None):
        self.load_images()
        self.x = x if x is not None else random.randint(100, get_canvas_width() - 100)
        self.y = y if y is not None else random.randint(100, get_canvas_height() - 100)
        self.dir = 0.0  # 이동 방향 (라디안)
        self.speed = 0.0
        self.frame = random.randint(0, 9)
        self.state = 'Idle'
        self.ball_count = 0  # 주운 공의 개수

        # 1280x720 화면 안에 표시되는 블랙보드 목적지
        self.tx, self.ty = 1000, 600
        self.last_target = None
        self.target_mode = None
        self.arrival_distance = 2.0

        self.blackboard = py_trees.blackboard.Client(name='Zombie Blackboard')
        self.blackboard.register_key(
            key=TARGET_KEY,
            access=py_trees.common.Access.WRITE,
        )
        self.blackboard.set(TARGET_KEY, (self.tx, self.ty))
        self.target_reader = py_trees.blackboard.Client(name='Zombie Target Reader')
        self.target_reader.register_key(
            key=TARGET_KEY,
            access=py_trees.common.Access.READ,
        )

        boy_sequence = py_trees.composites.Sequence(
            name='Chase Boy',
            memory=False,
        )
        boy_sequence.add_children([
            SetBoyTargetIfNear(self, self.blackboard),
            SetTargetFromBlackboard(self, self.target_reader),
            MoveToTarget(self),
        ])

        flee_sequence = py_trees.composites.Sequence(
            name='Flee From Boy',
            memory=False,
        )
        flee_sequence.add_children([
            SetFleeTargetIfOutnumbered(self, self.blackboard),
            SetTargetFromBlackboard(self, self.target_reader),
            MoveToTarget(self),
        ])

        ball_sequence = py_trees.composites.Sequence(
            name='Collect Nearby Ball',
            memory=False,
        )
        ball_sequence.add_children([
            SetBallTargetIfNear(self, self.blackboard),
            SetTargetFromBlackboard(self, self.target_reader),
            MoveToTarget(self),
        ])

        random_sequence = py_trees.composites.Sequence(
            name='Wander Randomly',
            memory=False,
        )
        random_sequence.add_children([
            SetRandomTarget(self, self.blackboard),
            SetTargetFromBlackboard(self, self.target_reader),
            MoveToTarget(self),
        ])

        wander_selector = py_trees.composites.Selector(
            name='Wander Target Selector',
            memory=False,
        )
        wander_selector.add_children([ball_sequence, random_sequence])

        root = py_trees.composites.Selector(
            name='Zombie Target Selector',
            memory=False,
        )
        root.add_children([flee_sequence, boy_sequence, wander_selector])
        self.behavior_tree = py_trees.trees.BehaviourTree(root)
        self.behavior_tree.setup(timeout=15)

    def update(self):
        dt = game_framework.frame_time
        self.frame = (self.frame + FRAMES_PER_ACTION * ACTION_PER_TIME * dt) % FRAMES_PER_ACTION
        self.behavior_tree.tick()

    def draw(self):
        image = Zombie.images[self.state][int(self.frame)]
        if math.cos(self.dir) < 0:  # 왼쪽을 향하고 있으면 좌우 반전
            image.composite_draw(0, 'h', self.x, self.y, 100, 100)
        else:
            image.draw(self.x, self.y, 100, 100)
        Zombie.font.draw(self.x - 10, self.y + 60, f'{self.ball_count}', (0, 0, 255))
        Zombie.marker_image.draw(self.tx + 25, self.ty - 25)  # 목표 위치 표시
        Zombie.font.draw(20, get_canvas_height() - 30, f'Blackboard Target: ({self.tx}, {self.ty})', (255, 255, 0))
        draw_rectangle(*self.get_bb())

    # 바운딩 박스: (left, bottom, right, top)
    def get_bb(self):
        return self.x - 50, self.y - 50, self.x + 50, self.y + 50

    def handle_collision(self, group, other):
        if group == 'zombie:ball':
            self.ball_count += 1
