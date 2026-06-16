import numpy as np
import random
import time
from datetime import datetime

# =========================
# Definicja akcji
# =========================
ACTIONS = [
    {"name": "aggressive", "timeout": 30,  "presence_thr": 0.5},
    {"name": "balanced",   "timeout": 120, "presence_thr": 0.6},
    {"name": "relaxed",    "timeout": 300, "presence_thr": 0.7},
    {"name": "lazy",       "timeout": 600, "presence_thr": 0.8},
]

NUM_ACTIONS = len(ACTIONS)
CONTEXT_DIM = 5
ALPHA = 0.6

# =========================
# LinUCB
# =========================
class LinUCBBandit:
    def __init__(self):
        self.A = [np.identity(CONTEXT_DIM) for _ in range(NUM_ACTIONS)]
        self.b = [np.zeros((CONTEXT_DIM, 1)) for _ in range(NUM_ACTIONS)]

    def select_action(self, context):
        ctx = context.reshape(-1, 1)
        scores = []

        for a in range(NUM_ACTIONS):
            A_inv = np.linalg.inv(self.A[a])
            theta = A_inv @ self.b[a]
            p = (theta.T @ ctx +
                 ALPHA * np.sqrt(ctx.T @ A_inv @ ctx))
            scores.append(p.item())

        return int(np.argmax(scores))

    def update(self, action, context, reward):
        ctx = context.reshape(-1, 1)
        self.A[action] += ctx @ ctx.T
        self.b[action] += reward * ctx

bandit = LinUCBBandit()

# =========================
# Symulacja pomieszczenia
# =========================
def simulate_environment(step):
    hour = (step // 20) % 24

    if 8 <= hour <= 18:
        presence_prob = random.uniform(0.6, 0.95)
    elif 18 < hour <= 22:
        presence_prob = random.uniform(0.3, 0.7)
    else:
        presence_prob = random.uniform(0.0, 0.2)

    temp = random.uniform(21, 24)
    rh = random.uniform(35, 50)

    # 10% szans na override (złe zgaśnięcie)
    override = random.random() < 0.1

    return {
        "hour": hour,
        "presence_prob": presence_prob,
        "temp": temp,
        "rh": rh,
        "override": override
    }

# =========================
# Kontekst
# =========================
def build_context(env):
    return np.array([
        env["hour"] / 24.0,
        env["presence_prob"],
        env["temp"] / 30.0,
        env["rh"] / 100.0,
        1.0 if env["override"] else 0.0
    ])

# =========================
# Nagroda
# =========================
def compute_reward(light_on, env):
    reward = 0.0

    if light_on and env["presence_prob"] < 0.3:
        reward -= 0.3

    if not env["override"]:
        reward += 1.0

    return reward

# =========================
# MAIN LOOP
# =========================
print("\n--- Decision Simulator ---\n")

for step in range(300):
    env = simulate_environment(step)
    context = build_context(env)

    action_id = bandit.select_action(context)
    action = ACTIONS[action_id]

    light_on = env["presence_prob"] > action["presence_thr"]
    reward = compute_reward(light_on, env)

    bandit.update(action_id, context, reward)

    print(
        f"[step {step:03d} | hour {env['hour']:02d}] "
        f"presence={env['presence_prob']:.2f} → "
        f"action={action['name']:<10} "
        f"(thr={action['presence_thr']}) → "
        f"LIGHT={'ON ' if light_on else 'OFF'} "
        f"reward={reward:+.2f}"
    )

    time.sleep(0.05)

print("\nSimulation finished.\n")
