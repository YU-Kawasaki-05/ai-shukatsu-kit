# job-hunt OS v2 test package.
import os

# 応募者ページの道具（tools/portal_*.py）は import 時に共通PWを読む。テストは本物の .env を要らないので、
# .env に無いときだけ使うダミー値を環境変数で渡す（本物のサイトには一切つながない）。
os.environ.setdefault("JOB_HUNT_PORTAL_PASSWORD", "dummy-common-pw-for-tests")
