
SHELL := C:/Windows/System32/cmd.exe

PYTHON := .venv/Scripts/python.exe

MQTT_HOST := 127.0.0.1
MQTT_PORT := 1883
MQTT_TOPIC := scale/events

BACKEND_PORT := 8000
APP_MODULE ?= app.main:app

.PHONY: help all broker backend subscribe publish check stop

# Default
all: broker backend

# Help
help:
	@echo SMART SCALE COMMANDS
	@echo ====================
	@echo make broker - Start MQTT Broker
	@echo make backend - Start FastAPI
	@echo make all - Start Broker and Backend
	@echo make subscribe - Listen to MQTT messages
	@echo make publish - Send test MQTT message
	@echo make check - Check services and ports
	@echo make stop - Stop running services

# MQTT Broker
broker:
	start "MQTT Broker" cmd /k "mosquitto -v"

# FastAPI Backend
backend:
	start "FastAPI Backend" cmd /k "cd /d backend && ..\$(PYTHON) -m uvicorn $(APP_MODULE) --reload --host 0.0.0.0 --port $(BACKEND_PORT)"

# MQTT Subscriber
subscribe:
	mosquitto_sub -h $(MQTT_HOST) -p $(MQTT_PORT) -t "$(MQTT_TOPIC)" -v

# MQTT Test Publisher
publish:
	mosquitto_pub -h $(MQTT_HOST) -p $(MQTT_PORT) -t "$(MQTT_TOPIC)" -m "{\"weight\":250,\"unit\":\"g\"}"

# Health Check
check:
	@echo Checking MQTT port...
	netstat -ano | findstr :$(MQTT_PORT)
	@echo Checking Backend...
	curl -s http://127.0.0.1:$(BACKEND_PORT)/docs

# Stop Services
stop:
	taskkill /FI "WINDOWTITLE eq MQTT Broker*" /T /F
	taskkill /FI "WINDOWTITLE eq FastAPI Backend*" /T /F
