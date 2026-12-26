SHELL := /bin/bash
JOBS ?= 2
RUN = docker compose --profile report run --rm --no-deps experiment
LAB = docker compose -f compose.research.yaml
.PHONY: build test config ci tune benchmark-full benchmark-replay benchmark-holdout benchmark-altitude benchmark-faults benchmark-recovery benchmark-feedback benchmark-resume benchmark-confirmation benchmark-switch benchmark-velocity benchmark-risk benchmark-expiry benchmark-deadline benchmark-delivery benchmark-retraction benchmark-jitter benchmark-latency benchmark-tracking inference research research-down
build:
	docker compose build simulator

config:
	docker compose --profile report --profile record config -q
	docker compose -f compose.compact.yaml config -q
	docker compose -f compose.px4.yaml config -q
	$(LAB) --profile mapping config -q

test: build
	$(RUN) python -m unittest discover -s /lab/src/drone_lab/tests -v

ci: config test
	$(RUN) ros2 run drone_lab research smoke --out /reports/ci --jobs $(JOBS)

tune: build
	$(RUN) ros2 run drone_lab research tune --out /reports/tune --jobs $(JOBS)

benchmark-full: build
	$(RUN) ros2 run drone_lab research full --out /reports/research --jobs $(JOBS)

benchmark-replay: build
	$(RUN) ros2 run drone_lab research replay --out /reports/replay --jobs $(JOBS)

benchmark-holdout: build
	$(RUN) ros2 run drone_lab research holdout --out /reports/holdout --jobs $(JOBS)

benchmark-altitude: build
	$(RUN) ros2 run drone_lab altitude --out /reports/altitude --jobs $(JOBS)

benchmark-faults: build
	$(RUN) ros2 run drone_lab fault_eval --out /reports/faults --jobs $(JOBS)

benchmark-recovery: build
	$(RUN) ros2 run drone_lab recovery_eval --out /reports/recovery --jobs $(JOBS)

benchmark-feedback: build
	$(RUN) ros2 run drone_lab feedback_eval --out /reports/feedback --jobs $(JOBS)

benchmark-resume: build
	$(RUN) ros2 run drone_lab resume_eval --out /reports/resume --jobs $(JOBS)

benchmark-confirmation: build
	$(RUN) ros2 run drone_lab confirmation_eval --out /reports/confirmation --jobs $(JOBS)

benchmark-switch: build
	$(RUN) ros2 run drone_lab switch_eval --out /reports/switch --jobs $(JOBS)

benchmark-velocity: build
	$(RUN) ros2 run drone_lab velocity_eval --out /reports/velocity --jobs $(JOBS)

benchmark-risk: build
	$(RUN) ros2 run drone_lab risk_eval --out /reports/risk --jobs $(JOBS)

benchmark-expiry: build
	$(RUN) ros2 run drone_lab expiry_eval --out /reports/expiry --jobs $(JOBS)

benchmark-deadline: build
	docker compose --profile report run --rm --no-deps -v "$(CURDIR)/docs/v1.11:/baseline:ro" experiment ros2 run drone_lab deadline_eval --baseline /baseline --out /reports/deadline --jobs $(JOBS)

benchmark-delivery: build
	$(RUN) ros2 run drone_lab delivery_eval --out /reports/delivery --jobs $(JOBS)

benchmark-retraction: build
	$(RUN) ros2 run drone_lab retraction_eval --out /reports/retraction --jobs $(JOBS)

benchmark-jitter: build
	$(RUN) ros2 run drone_lab jitter_eval --out /reports/jitter --jobs $(JOBS)

benchmark-latency: build
	$(RUN) ros2 run drone_lab latency_eval --out /reports/latency --jobs $(JOBS)

.PHONY: benchmark-mode benchmark-backlog
benchmark-mode: build
	$(RUN) ros2 run drone_lab mode_eval --out /reports/mode --jobs $(JOBS)

benchmark-backlog: build
	$(RUN) ros2 run drone_lab backlog_eval --out /reports/backlog --jobs $(JOBS)

benchmark-tracking: build
	$(RUN) ros2 run drone_lab tracking_eval --out /reports/tracking

inference: build
	$(RUN) ros2 run drone_lab inference

research:
	$(LAB) up --build -d

research-down:
	$(LAB) --profile mapping down
