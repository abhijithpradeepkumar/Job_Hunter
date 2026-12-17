"""Skill vocabulary and role categories. Each skill is a canonical name
mapped to a regex. Keep patterns strict: false matches inflate scores."""
from __future__ import annotations

import re

SKILLS: dict[str, str] = {
    # robotics core
    "ros": r"\bros\b(?!\s*2)|\bros1\b|robot operating system",
    "ros 2": r"\bros\s?2\b|\bros2\b",
    "nav2": r"\bnav2\b|navigation2|navigation stack",
    "slam": r"\bslam\b|simultaneous locali[sz]ation and mapping",
    "localization": r"\blocali[sz]ation\b|\bamcl\b|state estimation",
    "autonomous navigation": r"autonomous navigation|\bnavigation\b",
    "path planning": r"path[- ]planning|trajectory planning|route planning",
    "motion planning": r"motion planning|\bompl\b|trajectory optimi[sz]ation",
    "multi-robot": r"multi[- ]robot|fleet management|robot fleet|multi[- ]agent path",
    "kinematics": r"\bkinematics\b|inverse kinematics|\bdynamics\b",
    "control systems": r"control (theory|systems|engineering)|\bpid\b|\bmpc\b|model predictive control",
    "manipulation": r"\bmanipulation\b|\bmanipulator|grasp(ing)?\b|pick[- ]and[- ]place",
    "robotic arm": r"robot(ic)? arm|\bcobot|industrial robot",
    "moveit": r"\bmoveit\b",
    "urdf": r"\burdf\b|\bxacro\b",
    "rviz": r"\brviz\b",
    "gazebo": r"\bgazebo\b|ignition gazebo|\bisaac sim\b|\bwebots\b",
    "simulation": r"\bsimulation\b|\bsimulator\b",
    "sensor fusion": r"sensor fusion|kalman filter|\bekf\b|\bukf\b|particle filter",
    "lidar": r"\blidar\b|laser scanner|point cloud",
    "perception": r"\bperception\b",
    "reinforcement learning": r"reinforcement learning|\brl\b(?= )",
    "px4": r"\bpx4\b",
    "ardupilot": r"\bardupilot\b|mavlink|mavros",
    "uav": r"\buav|\buas\b|unmanned aerial|\bdrones?\b|multirotor|quadcopter",
    # software
    "python": r"\bpython\b",
    "c++": r"c\+\+|\bcpp\b",
    "c": r"\bc(?![+#\w])(?=\s*(/|,|and|or|\)|programming|language|\.))",
    "rust": r"\brust\b",
    "java": r"\bjava\b(?!script)",
    "matlab": r"\bmatlab\b|simulink",
    "linux": r"\blinux\b|\bubuntu\b",
    "git": r"\bgit\b|github|gitlab",
    "docker": r"\bdocker\b|container",
    "ci/cd": r"\bci/cd\b|continuous integration|jenkins|github actions",
    "flask": r"\bflask\b",
    "rest api": r"\brest(ful)?\b[- ]*apis?\b|\brest\b services",
    "sql": r"\bsql\b|mysql|postgres",
    "mysql": r"\bmysql\b",
    "etl": r"\betl\b|data pipelines?",
    "pandas": r"\bpandas\b",
    "numpy": r"\bnumpy\b",
    "machine learning": r"machine learning|\bml\b",
    "deep learning": r"deep learning|neural network",
    "pytorch": r"\bpytorch\b|\btorch\b",
    "tensorflow": r"\btensorflow\b|\bkeras\b",
    "computer vision": r"computer vision|\bmachine vision\b|image processing",
    "opencv": r"\bopencv\b",
    "object detection": r"object detection|\byolo\b|segmentation",
    "cuda": r"\bcuda\b|\btensorrt\b|\bjetson\b",
    # embedded
    "embedded systems": r"\bembedded\b",
    "firmware": r"\bfirmware\b",
    "rtos": r"\brtos\b|freertos|zephyr|real[- ]time operating",
    "microcontrollers": r"microcontroller|\bmcu\b|\bstm32\b|\barm cortex|\bnrf5",
    "arduino": r"\barduino\b",
    "esp32": r"\besp32\b|\besp8266\b",
    "raspberry pi": r"raspberry pi",
    "uart": r"\buart\b",
    "i2c": r"\bi2c\b|\bi²c\b",
    "spi": r"\bspi\b",
    "can bus": r"\bcan[- ]?bus\b|\bcanopen\b|\bcan\b(?= (protocol|interface|communication))",
    "pcb": r"\bpcb\b|altium|kicad|schematic",
    "electronics": r"\belectronics\b|circuit design",
    "fpga": r"\bfpga\b|\bverilog\b|\bvhdl\b",
    "plc": r"\bplc\b|\bscada\b",
    "cad": r"\bcad\b|solidworks|fusion 360|\bcatia\b",
}
SKILL_PATTERNS = {k: re.compile(v, re.I) for k, v in SKILLS.items()}

# Words that mark a robotics role (title gets more weight than body).
ROBOTICS_TITLE = re.compile(
    r"robot|\bros\b|ros\s?2|slam|autonom|navigation|perception|uav|drone|\bamr\b|\bagv\b|"
    r"mechatronic|embedded|firmware|computer vision|machine vision|px4|ardupilot|manipulat|"
    r"motion planning|controls? engineer|localization|lidar|self[- ]driving|humanoid|cobot", re.I)
ROBOTICS_BODY = re.compile(
    r"robot|\bros\b|ros\s?2|slam|autonomous|navigation|perception|\buav|drone|\bamr\b|\bagv\b|"
    r"mechatronic|lidar|manipulat|motion planning|kinematic|actuator|sensor fusion|gazebo|"
    r"moveit|humanoid|cobot|embedded|firmware|microcontroller", re.I)
GENERIC_IT_TITLE = re.compile(
    r"\b(front[- ]?end|web developer|wordpress|php|salesforce|sap\b|seo|marketing|sales|account "
    r"executive|recruit|customer success|support specialist|devops|data analyst|business analyst|"
    r"product manager|ui/ux|designer|\.net|java developer|full[- ]?stack|accountant|hr\b|legal)", re.I)
SENIOR_TITLE = re.compile(r"\b(senior|sr\.?|staff|principal|lead|head of|director|manager|architect|vp|cto|ceo|chief|co-?founder|founding)\b", re.I)
# Roles that are not engineering positions even when they mention robots.
NON_ENGINEERING_TITLE = re.compile(r"\b(operator|technician|data collect\w*|teleoperat\w*|pilot|driver|assembler|"
                                   r"recruit\w*|sales|marketing|account|finance|counsel|people|talent)\b", re.I)
JUNIOR_TITLE = re.compile(r"\b(intern(ship)?|graduate|grad|junior|jr\.?|trainee|entry[- ]level|new grad|"
                          r"werkstudent|working student|apprentice|associate|early career|fresher)\b", re.I)

CATEGORIES: list[tuple[str, str]] = [
    ("Internship / Graduate", r"\bintern|graduate|new grad|trainee|werkstudent|working student|apprentice"),
    ("PX4 / ArduPilot Developer", r"px4|ardupilot"),
    ("UAV / Drone Engineer", r"\buav|drone|unmanned aerial|flight software|autopilot"),
    ("SLAM Engineer", r"\bslam\b|locali[sz]ation|mapping engineer"),
    ("Autonomous Navigation Engineer", r"navigation|autonomy|autonomous|motion planning|path planning|self[- ]driving"),
    ("ROS / ROS 2 Engineer", r"\bros\b|ros\s?2"),
    ("Robot Perception Engineer", r"perception|lidar|sensor fusion"),
    ("Computer Vision Engineer", r"computer vision|machine vision|vision engineer|image"),
    ("AMR / AGV Engineer", r"\bamr\b|\bagv\b|mobile robot|fleet"),
    ("Robotics Test Engineer", r"\btest|validation|verification|\bqa\b"),
    ("Robot Integration Engineer", r"integration|commissioning|field (service|application)|deployment|application engineer"),
    ("Robotics Research Engineer", r"research|scientist|phd|postdoc"),
    ("Firmware Engineer", r"firmware"),
    ("Embedded Software Developer", r"embedded software|embedded developer|embedded c"),
    ("Embedded Systems Engineer", r"embedded"),
    ("Mechatronics Engineer", r"mechatronic"),
    ("AI Engineer (Robotics)", r"\bai\b|machine learning|\bml\b|deep learning|reinforcement"),
    ("Robotics Software Engineer", r"robotics software|software engineer.*robot|robot.*software"),
    ("Robotics Engineer", r"robot"),
]
CATEGORY_PATTERNS = [(name, re.compile(p, re.I)) for name, p in CATEGORIES]

FLAG_PATTERNS = {
    "ROS 2": re.compile(r"\bros\s?2\b", re.I),
    "SLAM": re.compile(r"\bslam\b", re.I),
    "Navigation": re.compile(r"autonomous navigation|\bnav2\b|path planning|motion planning", re.I),
    "Embedded": re.compile(r"\bembedded\b|\bfirmware\b|microcontroller", re.I),
    "Computer Vision": re.compile(r"computer vision|opencv|machine vision", re.I),
}


def find_skills(text: str) -> list[str]:
    return [k for k, pat in SKILL_PATTERNS.items() if pat.search(text or "")]


def classify_category(title: str, description: str = "") -> str:
    for name, pat in CATEGORY_PATTERNS:
        if pat.search(title or ""):
            # a "test" or "integration" title only counts in a robotics context
            return name
    for name, pat in CATEGORY_PATTERNS[1:]:
        if name in ("Robotics Test Engineer", "Robot Integration Engineer", "Robotics Research Engineer"):
            continue
        if pat.search((description or "")[:1500]):
            return name
    return "Other"


def flags_for(text: str) -> list[str]:
    return [f for f, pat in FLAG_PATTERNS.items() if pat.search(text or "")]
