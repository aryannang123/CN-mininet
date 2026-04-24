#!/bin/bash

echo "Cleaning previous runs..."
sudo mn -c
sudo pkill -f pox

echo "Starting POX controller..."
cd ~/pox
python3.8 ./pox.py log.level --CRITICAL openflow.discovery ext.controller &

sleep 3

echo "Starting Mininet topology..."
sudo python3 ~/topology.py