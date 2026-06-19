import serial
import csv
import time
import argparse

def main():
    parser = argparse.ArgumentParser(description="Collect data from serial port")
    parser.add_argument('--port', type=str, default='COM3', help='Serial port (e.g. COM3)')
    parser.add_argument('--baud', type=int, default=115200, help='Baud rate')
    parser.add_argument('--output', type=str, default='normal_data.csv', help='Output CSV file')
    parser.add_argument('--window-size', type=int, default=200, help='Number of samples per window (e.g. 200)')
    parser.add_argument('--num-windows', type=int, default=100, help='Number of windows to collect (e.g. 100-200)')
    args = parser.parse_args()

    try:
        ser = serial.Serial(args.port, args.baud, timeout=1)
        print(f"Connected to {args.port} at {args.baud} baud")
    except Exception as e:
        print(f"Failed to connect: {e}")
        return

    window_count = 0
    current_window = []

    print(f"Collecting {args.num_windows} windows of {args.window_size} samples each...")
    print("Zbieranie danych dla stanu: brak anomalii / stan normalny (do NanoEdge Studio).")

    with open(args.output, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        try:
            while window_count < args.num_windows:
                line = ser.readline().decode('utf-8').strip()
                if line:
                    parts = line.split(',')
                    if len(parts) == 3:
                        current_window.extend([part.strip() for part in parts])
                        
                        if len(current_window) >= args.window_size * 3:
                            writer.writerow(current_window[:args.window_size * 3])
                            window_count += 1
                            print(f"Saved window {window_count}/{args.num_windows}")
                            current_window = []
        except KeyboardInterrupt:
            print("\nStopped.")
            
    print(f"Done. Saved {window_count} windows to {args.output}")

if __name__ == "__main__":
    main()
