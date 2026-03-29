#!/bin/bash
pkill -f "python.*app.py"
pkill -f "vite|npm"
cd ~/lego-sorter/backend && python3 app.py &
cd ~/lego-sorter/frontend && npm run dev &
