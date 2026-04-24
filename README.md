# 🚀 SDN-Based Path Tracing Tool (Mininet + POX)

## 📌 Overview

This project implements a **Software Defined Networking (SDN) based Path Tracing Tool** using **Mininet** and the **POX controller**.

It dynamically discovers network topology and displays the **actual path taken by packets** between hosts using OpenFlow.

---

## 🎯 Features

* 🔍 Real-time path tracing between hosts
* 🌐 Dynamic topology discovery
* ⚡ BFS-based shortest path computation
* 📡 OpenFlow-based packet forwarding
* 🧠 MAC learning + flow rule installation

---

## 🏗️ Network Topology

Linear topology with 3 switches and 4 hosts:

```
h1 — s1 — s2 — s3 — h4
        |    |     
        h2   h3     
```

---

## 🧪 How It Works

1. Switches connect to POX controller
2. Controller discovers topology using LLDP
3. MAC addresses are learned dynamically
4. On ICMP packets:

   * Controller computes shortest path (BFS)
   * Displays path from source to destination

---

## ⚙️ Requirements

* Ubuntu / Linux
* Python 3.8 (recommended)
* Mininet
* POX Controller

---

## ▶️ How to Run

### Step 1: Clean environment

```bash
sudo mn -c
sudo pkill -f pox
```

### Step 2: Start POX Controller

```bash
cd ~/pox
python3.8 ./pox.py log.level --CRITICAL openflow.discovery ext.controller
```

### Step 3: Run Topology

```bash
sudo python3 topology.py
```

### Step 4: Test

```bash
pingall
h1 ping -c 3 h4
```

---

## 📸 Screenshots

### 🔹 Pox Controller

![alt text](screenshots/image.png)

---

### 🔹 Ping Commands

![alt text](screenshots/image (1).png)
![alt text](screenshots/image(4).png)
![alt text](screenshots/image (5).png)

---

### 🔹 Path Outputs

![alt text](screenshots/image (2).png)
![alt text](screenshots/image (3).png)

---

