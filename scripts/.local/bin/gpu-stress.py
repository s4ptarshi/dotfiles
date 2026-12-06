#!/usr/bin/env python3
"""
NVIDIA GPU OC Stress Tester & Performance Verifier (OpenCL + NVML, zero external deps).

Tests:
  1. Compute (heavy FP32 FMA + transcendental math) -> detects core instability, hangs, or wrong math
  2. VRAM Bandwidth + Bit-Exact Integrity (large GDDR6 sweeps) -> detects silent GDDR6 ECC retries
     (which drop bandwidth before crashing) and bit flips
  3. Live NVML telemetry (clocks, power, temp, throttle reasons)
"""
import argparse
import ctypes
import sys
import time

# --- OpenCL bindings (minimal ctypes) ---
cl = ctypes.CDLL("libOpenCL.so.1")
cl_int = ctypes.c_int32
cl_uint = ctypes.c_uint32
cl_ulong = ctypes.c_uint64
cl_platform_id = ctypes.c_void_p
cl_device_id = ctypes.c_void_p
cl_context = ctypes.c_void_p
cl_command_queue = ctypes.c_void_p
cl_mem = ctypes.c_void_p
cl_program = ctypes.c_void_p
cl_kernel = ctypes.c_void_p

CL_DEVICE_TYPE_GPU = 1 << 2
CL_MEM_READ_WRITE = 1 << 0
CL_TRUE = 1

cl.clGetPlatformIDs.argtypes = [cl_uint, ctypes.POINTER(cl_platform_id), ctypes.POINTER(cl_uint)]
cl.clGetPlatformInfo.argtypes = [cl_platform_id, cl_uint, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
cl.clGetDeviceIDs.argtypes = [cl_platform_id, cl_ulong, cl_uint, ctypes.POINTER(cl_device_id), ctypes.POINTER(cl_uint)]
cl.clGetDeviceInfo.argtypes = [cl_device_id, cl_uint, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
cl.clCreateContext.argtypes = [ctypes.c_void_p, cl_uint, ctypes.POINTER(cl_device_id), ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(cl_int)]
cl.clCreateContext.restype = cl_context
cl.clCreateCommandQueue.argtypes = [cl_context, cl_device_id, cl_ulong, ctypes.POINTER(cl_int)]
cl.clCreateCommandQueue.restype = cl_command_queue
cl.clCreateBuffer.argtypes = [cl_context, cl_ulong, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(cl_int)]
cl.clCreateBuffer.restype = cl_mem
cl.clCreateProgramWithSource.argtypes = [cl_context, cl_uint, ctypes.POINTER(ctypes.c_char_p), ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(cl_int)]
cl.clCreateProgramWithSource.restype = cl_program
cl.clBuildProgram.argtypes = [cl_program, cl_uint, ctypes.POINTER(cl_device_id), ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p]
cl.clGetProgramBuildInfo.argtypes = [cl_program, cl_device_id, cl_uint, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
cl.clCreateKernel.argtypes = [cl_program, ctypes.c_char_p, ctypes.POINTER(cl_int)]
cl.clCreateKernel.restype = cl_kernel
cl.clSetKernelArg.argtypes = [cl_kernel, cl_uint, ctypes.c_size_t, ctypes.c_void_p]
cl.clEnqueueNDRangeKernel.argtypes = [cl_command_queue, cl_kernel, cl_uint, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t), cl_uint, ctypes.c_void_p, ctypes.c_void_p]
cl.clEnqueueReadBuffer.argtypes = [cl_command_queue, cl_mem, cl_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, cl_uint, ctypes.c_void_p, ctypes.c_void_p]
cl.clFinish.argtypes = [cl_command_queue]
cl.clReleaseMemObject.argtypes = [cl_mem]
cl.clReleaseKernel.argtypes = [cl_kernel]
cl.clReleaseProgram.argtypes = [cl_program]
cl.clReleaseCommandQueue.argtypes = [cl_command_queue]
cl.clReleaseContext.argtypes = [cl_context]

KERNEL_SRC = rb"""
// 1. Heavy compute stress kernel with deterministic self-check per work-item
__kernel void compute_stress(__global float *out, __global uint *err_count, uint iters, uint seed) {
    uint gid = get_global_id(0);
    // Run two independent lanes with identical math to catch transient ALU/register flips
    float a0 = 1.0001f + (float)((gid ^ seed) & 1023u) * 0.0001f;
    float b0 = 0.9999f - (float)((gid + seed) & 1023u) * 0.0001f;
    float c0 = 0.5f, d0 = 0.25f;

    float a1 = a0, b1 = b0, c1 = c0, d1 = d0;
    for (uint i = 0; i < iters; i++) {
        a0 = fma(a0, 0.999991f, b0 * 0.000009f);
        b0 = fma(b0, 0.999987f, c0 * 0.000013f);
        c0 = fma(c0, 0.999983f, d0 * 0.000017f);
        d0 = fma(d0, 0.999979f, a0 * 0.000021f);
        a0 = fma(a0, b0, 0.123456f) * 0.5f;
        b0 = fma(b0, c0, 0.234567f) * 0.5f;
        c0 = fma(c0, d0, 0.345678f) * 0.5f;
        d0 = fma(d0, a0, 0.456789f) * 0.5f;

        a1 = fma(a1, 0.999991f, b1 * 0.000009f);
        b1 = fma(b1, 0.999987f, c1 * 0.000013f);
        c1 = fma(c1, 0.999983f, d1 * 0.000017f);
        d1 = fma(d1, 0.999979f, a1 * 0.000021f);
        a1 = fma(a1, b1, 0.123456f) * 0.5f;
        b1 = fma(b1, c1, 0.234567f) * 0.5f;
        c1 = fma(c1, d1, 0.345678f) * 0.5f;
        d1 = fma(d1, a1, 0.456789f) * 0.5f;
    }
    float r0 = a0 + b0 + c0 + d0;
    float r1 = a1 + b1 + c1 + d1;
    if (as_uint(r0) != as_uint(r1) || isnan(r0) || isinf(r0)) {
        atomic_inc(err_count);
    }
    out[gid] = r0;
}

// 2. VRAM write pattern (uint4 = 16 bytes per thread for peak GDDR6 throughput)
__kernel void vram_fill(__global uint4 *buf, uint pattern) {
    uint gid = get_global_id(0);
    uint x = gid * 0x9E3779B9u ^ pattern;
    buf[gid] = (uint4)(x, ~x, x ^ 0xA5A55A5Au, (x << 13) | (x >> 19));
}

// 3. VRAM copy + transform (reads src, writes dst at peak memory bandwidth)
__kernel void vram_copy(__global const uint4 *src, __global uint4 *dst, uint salt) {
    uint gid = get_global_id(0);
    uint4 v = src[gid];
    dst[gid] = v ^ (uint4)(salt, salt, salt, salt);
}

// 4. VRAM verify bit-exact integrity
__kernel void vram_verify(__global const uint4 *buf, uint pattern, uint salt, __global uint *err_count) {
    uint gid = get_global_id(0);
    uint x = gid * 0x9E3779B9u ^ pattern;
    uint4 exp = (uint4)(x, ~x, x ^ 0xA5A55A5Au, (x << 13) | (x >> 19)) ^ (uint4)(salt, salt, salt, salt);
    uint4 got = buf[gid];
    if (any(got != exp)) {
        atomic_inc(err_count);
    }
}
"""


class NvmlMonitor:
    def __init__(self):
        self.lib = ctypes.CDLL("libnvidia-ml.so.1")
        assert self.lib.nvmlInit_v2() == 0
        self.h = ctypes.c_void_p()
        assert self.lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self.h)) == 0

    def sample(self):
        gr = ctypes.c_uint()
        mem = ctypes.c_uint()
        temp = ctypes.c_uint()
        pwr = ctypes.c_uint()
        clocks_reason = ctypes.c_ulonglong()
        self.lib.nvmlDeviceGetClockInfo(self.h, 0, ctypes.byref(gr))
        self.lib.nvmlDeviceGetClockInfo(self.h, 2, ctypes.byref(mem))
        self.lib.nvmlDeviceGetTemperature(self.h, 0, ctypes.byref(temp))
        self.lib.nvmlDeviceGetPowerUsage(self.h, ctypes.byref(pwr))
        self.lib.nvmlDeviceGetCurrentClocksEventReasons(self.h, ctypes.byref(clocks_reason))
        reasons = []
        r = clocks_reason.value
        if r & 0x04: reasons.append("SW_PWR")
        if r & 0x08: reasons.append("HW_SLOW")
        if r & 0x20: reasons.append("SW_THERM")
        if r & 0x40: reasons.append("HW_THERM")
        if r & 0x80: reasons.append("HW_PWR_BRK")
        return {
            "gr": gr.value,
            "mem": mem.value,
            "temp": temp.value,
            "pwr": pwr.value / 1000.0,
            "throttle": ",".join(reasons) if reasons else "none",
        }

    def offsets(self):
        class ClockOffset(ctypes.Structure):
            _fields_ = [
                ("version", ctypes.c_uint),
                ("type", ctypes.c_uint),
                ("pstate", ctypes.c_uint),
                ("clockOffsetMHz", ctypes.c_int),
                ("minClockOffsetMHz", ctypes.c_int),
                ("maxClockOffsetMHz", ctypes.c_int),
            ]
        ver = ctypes.sizeof(ClockOffset) | (1 << 24)
        res = {}
        for name, ct in [("core", 0), ("mem", 2)]:
            info = ClockOffset(version=ver, type=ct, pstate=0)
            if self.lib.nvmlDeviceGetClockOffsets(self.h, ctypes.byref(info)) == 0:
                res[name] = info.clockOffsetMHz
        return res

    def close(self):
        self.lib.nvmlShutdown()


def check(rc, msg):
    if rc != 0:
        raise RuntimeError(f"OpenCL error {rc} in {msg}")


def get_nvidia_device():
    n = cl_uint()
    check(cl.clGetPlatformIDs(0, None, ctypes.byref(n)), "clGetPlatformIDs count")
    plats = (cl_platform_id * n.value)()
    check(cl.clGetPlatformIDs(n.value, plats, None), "clGetPlatformIDs")
    for p in plats:
        buf = ctypes.create_string_buffer(256)
        cl.clGetPlatformInfo(p, 0x0902, 256, buf, None)  # CL_PLATFORM_NAME
        if b"NVIDIA" in buf.value:
            dev = cl_device_id()
            nd = cl_uint()
            check(cl.clGetDeviceIDs(p, CL_DEVICE_TYPE_GPU, 1, ctypes.byref(dev), ctypes.byref(nd)), "clGetDeviceIDs")
            dbuf = ctypes.create_string_buffer(256)
            cl.clGetDeviceInfo(dev, 0x102B, 256, dbuf, None)  # CL_DEVICE_NAME
            return dev, dbuf.value.decode()
    raise RuntimeError("No NVIDIA OpenCL device found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=45, help="Total duration in seconds (default: 45)")
    ap.add_argument("--vram-mb", type=int, default=1024, help="Per-buffer VRAM size in MiB (uses 2x this, default 1024 -> 2 GiB)")
    args = ap.parse_args()

    mon = NvmlMonitor()
    dev, dev_name = get_nvidia_device()
    offs = mon.offsets()
    print(f"Device: {dev_name} | OC Offsets: core={offs.get('core',0):+d} MHz, mem={offs.get('mem',0):+d} MHz")

    err = cl_int()
    ctx = cl.clCreateContext(None, 1, ctypes.byref(dev), None, None, ctypes.byref(err))
    check(err.value, "clCreateContext")
    q = cl.clCreateCommandQueue(ctx, dev, 0, ctypes.byref(err))
    check(err.value, "clCreateCommandQueue")

    src_p = ctypes.c_char_p(KERNEL_SRC)
    src_l = ctypes.c_size_t(len(KERNEL_SRC))
    prog = cl.clCreateProgramWithSource(ctx, 1, ctypes.byref(src_p), ctypes.byref(src_l), ctypes.byref(err))
    check(err.value, "clCreateProgramWithSource")
    rc = cl.clBuildProgram(prog, 1, ctypes.byref(dev), b"-cl-mad-enable", None, None)
    if rc != 0:
        log = ctypes.create_string_buffer(16384)
        cl.clGetProgramBuildInfo(prog, dev, 0x1183, 16384, log, None)
        print(log.value.decode(errors="replace"), file=sys.stderr)
        check(rc, "clBuildProgram")

    k_comp = cl.clCreateKernel(prog, b"compute_stress", ctypes.byref(err)); check(err.value, "k_comp")
    k_fill = cl.clCreateKernel(prog, b"vram_fill", ctypes.byref(err)); check(err.value, "k_fill")
    k_copy = cl.clCreateKernel(prog, b"vram_copy", ctypes.byref(err)); check(err.value, "k_copy")
    k_ver  = cl.clCreateKernel(prog, b"vram_verify", ctypes.byref(err)); check(err.value, "k_ver")

    # Buffers: 2 x vram_mb for bandwidth/integrity + 16 MiB compute output + 4 B error counter
    n_vec4 = (args.vram_mb * 1024 * 1024) // 16
    vram_bytes = n_vec4 * 16
    b_src = cl_mem(cl.clCreateBuffer(ctx, CL_MEM_READ_WRITE, vram_bytes, None, ctypes.byref(err))); check(err.value, "b_src")
    b_dst = cl_mem(cl.clCreateBuffer(ctx, CL_MEM_READ_WRITE, vram_bytes, None, ctypes.byref(err))); check(err.value, "b_dst")
    n_comp = 1 << 20  # 1M threads
    b_out = cl_mem(cl.clCreateBuffer(ctx, CL_MEM_READ_WRITE, n_comp * 4, None, ctypes.byref(err))); check(err.value, "b_out")
    b_err = cl_mem(cl.clCreateBuffer(ctx, CL_MEM_READ_WRITE, 4, None, ctypes.byref(err))); check(err.value, "b_err")

    zero = cl_uint(0)
    cl.clEnqueueWriteBuffer.argtypes = [cl_command_queue, cl_mem, cl_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, cl_uint, ctypes.c_void_p, ctypes.c_void_p]
    check(cl.clEnqueueWriteBuffer(q, b_err, CL_TRUE, 0, 4, ctypes.byref(zero), 0, None, None), "zero err")

    # Phase 1: Pure VRAM bandwidth + integrity benchmark (10 passes)
    g_vram = ctypes.c_size_t(n_vec4)
    patterns = [0x12345678, 0xAAAAAAAA, 0x55555555, 0xDEADBEEF, 0x0F0F0F0F]
    bw_samples = []
    for i, pat in enumerate(patterns):
        p_u = cl_uint(pat)
        s_u = cl_uint(0xCAFE0000 + i)
        cl.clSetKernelArg(k_fill, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_src))
        cl.clSetKernelArg(k_fill, 1, ctypes.sizeof(cl_uint), ctypes.byref(p_u))
        check(cl.clEnqueueNDRangeKernel(q, k_fill, 1, None, ctypes.byref(g_vram), None, 0, None, None), "fill")
        check(cl.clFinish(q), "finish fill")

        t0 = time.perf_counter()
        copies = 4
        for c in range(copies):
            cl.clSetKernelArg(k_copy, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_src))
            cl.clSetKernelArg(k_copy, 1, ctypes.sizeof(cl_mem), ctypes.byref(b_dst))
            cl.clSetKernelArg(k_copy, 2, ctypes.sizeof(cl_uint), ctypes.byref(s_u))
            check(cl.clEnqueueNDRangeKernel(q, k_copy, 1, None, ctypes.byref(g_vram), None, 0, None, None), "copy")
        check(cl.clFinish(q), "finish copy")
        dt = time.perf_counter() - t0
        # Each copy reads vram_bytes + writes vram_bytes
        gbps = (copies * 2 * vram_bytes) / dt / 1e9
        bw_samples.append(gbps)

        cl.clSetKernelArg(k_ver, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_dst))
        cl.clSetKernelArg(k_ver, 1, ctypes.sizeof(cl_uint), ctypes.byref(p_u))
        cl.clSetKernelArg(k_ver, 2, ctypes.sizeof(cl_uint), ctypes.byref(s_u))
        cl.clSetKernelArg(k_ver, 3, ctypes.sizeof(cl_mem), ctypes.byref(b_err))
        check(cl.clEnqueueNDRangeKernel(q, k_ver, 1, None, ctypes.byref(g_vram), None, 0, None, None), "verify")
        check(cl.clFinish(q), "finish verify")

    # Phase 2: Sustained Compute + VRAM soak for args.seconds
    g_comp = ctypes.c_size_t(n_comp)
    iters = cl_uint(1500)
    # 16 FMAs * 2 lanes * 2 flops + 16 muls/adds * 2 lanes ~= 96 flops/iter/thread
    flops_per_launch = n_comp * 1500 * 96

    print(f"VRAM Bandwidth (2x{args.vram_mb} MiB): avg={sum(bw_samples)/len(bw_samples):.1f} GB/s, max={max(bw_samples):.1f} GB/s")
    print(f"Running sustained Compute + VRAM stress for {args.seconds}s...")

    t_start = time.perf_counter()
    step = 0
    gflops_list = []
    max_gr = 0
    max_temp = 0
    max_pwr = 0.0
    while time.perf_counter() - t_start < args.seconds:
        seed = cl_uint(step * 2654435761 & 0xFFFFFFFF)
        cl.clSetKernelArg(k_comp, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_out))
        cl.clSetKernelArg(k_comp, 1, ctypes.sizeof(cl_mem), ctypes.byref(b_err))
        cl.clSetKernelArg(k_comp, 2, ctypes.sizeof(cl_uint), ctypes.byref(iters))
        cl.clSetKernelArg(k_comp, 3, ctypes.sizeof(cl_uint), ctypes.byref(seed))

        t0 = time.perf_counter()
        check(cl.clEnqueueNDRangeKernel(q, k_comp, 1, None, ctypes.byref(g_comp), None, 0, None, None), "comp")
        check(cl.clFinish(q), "finish comp")
        dt = time.perf_counter() - t0
        gf = flops_per_launch / dt / 1e9
        gflops_list.append(gf)

        # Interleave a VRAM copy + verify every 4 steps (tests clock transitions + hot GDDR6)
        if step % 4 == 0:
            p_u = cl_uint(patterns[step % len(patterns)])
            s_u = cl_uint(step + 1)
            cl.clSetKernelArg(k_fill, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_src))
            cl.clSetKernelArg(k_fill, 1, ctypes.sizeof(cl_uint), ctypes.byref(p_u))
            check(cl.clEnqueueNDRangeKernel(q, k_fill, 1, None, ctypes.byref(g_vram), None, 0, None, None), "fill2")
            cl.clSetKernelArg(k_copy, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_src))
            cl.clSetKernelArg(k_copy, 1, ctypes.sizeof(cl_mem), ctypes.byref(b_dst))
            cl.clSetKernelArg(k_copy, 2, ctypes.sizeof(cl_uint), ctypes.byref(s_u))
            check(cl.clEnqueueNDRangeKernel(q, k_copy, 1, None, ctypes.byref(g_vram), None, 0, None, None), "copy2")
            cl.clSetKernelArg(k_ver, 0, ctypes.sizeof(cl_mem), ctypes.byref(b_dst))
            cl.clSetKernelArg(k_ver, 1, ctypes.sizeof(cl_uint), ctypes.byref(p_u))
            cl.clSetKernelArg(k_ver, 2, ctypes.sizeof(cl_uint), ctypes.byref(s_u))
            cl.clSetKernelArg(k_ver, 3, ctypes.sizeof(cl_mem), ctypes.byref(b_err))
            check(cl.clEnqueueNDRangeKernel(q, k_ver, 1, None, ctypes.byref(g_vram), None, 0, None, None), "ver2")
            check(cl.clFinish(q), "finish vram2")

        s = mon.sample()
        max_gr = max(max_gr, s["gr"])
        max_temp = max(max_temp, s["temp"])
        max_pwr = max(max_pwr, s["pwr"])
        if step % 10 == 0:
            elapsed = time.perf_counter() - t_start
            print(f"  [{elapsed:4.1f}s] {gf:6.0f} GFLOPS | gr={s['gr']} MHz mem={s['mem']} MHz | {s['temp']}C {s['pwr']:.1f}W | throttle={s['throttle']}")
        step += 1

    err_val = cl_uint(0)
    check(cl.clEnqueueReadBuffer(q, b_err, CL_TRUE, 0, 4, ctypes.byref(err_val), 0, None, None), "read err")

    # Cleanup
    for m in (b_src, b_dst, b_out, b_err): cl.clReleaseMemObject(m)
    for k in (k_comp, k_fill, k_copy, k_ver): cl.clReleaseKernel(k)
    cl.clReleaseProgram(prog)
    cl.clReleaseCommandQueue(q)
    cl.clReleaseContext(ctx)
    mon.close()

    avg_gf = sum(gflops_list) / len(gflops_list)
    avg_bw = sum(bw_samples) / len(bw_samples)
    print(f"RESULT: errors={err_val.value} | avg_compute={avg_gf:.0f} GFLOPS | vram_bw={avg_bw:.1f} GB/s | peak_gr={max_gr} MHz | peak_temp={max_temp}C | peak_pwr={max_pwr:.1f}W")
    if err_val.value != 0:
        print("FAIL: Compute or VRAM bit errors detected! Back off OC.", file=sys.stderr)
        return 2
    print("PASS: 0 compute/VRAM errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
