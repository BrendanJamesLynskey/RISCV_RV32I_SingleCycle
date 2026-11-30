#!/usr/bin/env python3
"""Directed audit tests for the BRV32P bug classes, run on the single-cycle core with Icarus.
Usage: python3 run_audit.py   (from tb/audit; needs iverilog)"""
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rv_asm import Asm
HERE = os.path.dirname(os.path.abspath(__file__)); RTL = os.path.join(HERE, '..', '..', 'rtl')
MSTATUS, MISA, MIE, MTVEC, MSCR, MEPC, MCAUSE, MTVAL = 0x300, 0x301, 0x304, 0x305, 0x340, 0x341, 0x342, 0x343
HANDLER = 0x80

def prologue(a):
    a.li(1, HANDLER); a.csrw(MTVEC, 1)
    a.li(20, 0x10000000)

def handler(a, resume):
    a.org(HANDLER)
    a.addi(14, 0, 1)
    a.csrr(10, MCAUSE); a.csrr(11, MEPC); a.csrr(12, MTVAL); a.csrr(13, MSTATUS)
    if resume:
        a.addi(11, 11, 4); a.csrw(MEPC, 11); a.mret()
    else:
        a.hang()

def build():
    T = {}
    def test(name, resume=False, irq_at=None, cycles=500):
        def deco(f):
            a = Asm(); prologue(a); f(a)
            a.hang()
            handler(a, resume)
            T[name] = (a, irq_at, cycles); return f
        return deco

    @test('csr_zimm_from_rs1_field')           # class 1b
    def _(a):
        a.csrrwi(7, MSCR, 9); a.csrr(2, MSCR)
        a.csrrsi(7, MSCR, 6); a.csrr(3, MSCR)
    @test('csr_rs1_rs2_pollution')             # class 1a: CSR addr bits name x(csr[4:0]); mscratch 0x340 -> x0, mepc 0x341 -> x1
        # write via rs1 while the register named by the CSR address bits holds garbage
    def _(a):
        a.li(1, 0x5555); a.li(5, 0x1234)
        a.csrrw(0, MSCR, 5); a.csrr(2, MSCR)
    @test('mepc_bit1_no_C')                    # class 1d/e: IALIGN=32, mepc[1:0] reads 0
    def _(a):
        a.li(1, 0x103); a.csrw(MEPC, 1); a.csrr(2, MEPC)
    @test('mret_returns', resume=True)         # classes 1/3: ecall -> handler -> mret
    def _(a):
        a.ecall(); a.addi(5, 0, 1)
    @test('csr_write_then_mret')               # class 3: write mepc directly before mret
    def _(a):
        a.li(1, 0x40); a.csrw(MEPC, 1); a.mret()
        a.org(0x40); a.addi(5, 0, 7)
    @test('mstatus_mpp_after_trap')            # class 6
    def _(a):
        a.csrw(MSTATUS, 0); a.ecall()
    @test('mstatus_mpp_read')                  # class 6
    def _(a):
        a.li(1, 0x1888); a.csrw(MSTATUS, 1); a.csrr(2, MSTATUS)
    @test('misa_nonzero')                      # class 8
    def _(a):
        a.csrr(2, MISA)
    @test('misaligned_jal_traps')              # class 7 (IALIGN=32: bit1 target must trap, cause 0)
    def _(a):
        a.jal_imm(1, 6)
    @test('misaligned_jalr_traps')
    def _(a):
        a.li(3, 0x22); a.jalr(1, 3, 0)
    @test('misaligned_branch_traps')
    def _(a):
        a.beq(0, 0, 'far'); a.label('far')
        a.raw(0)  # placeholder removed below
    @test('misaligned_lw')                     # class 7: must trap (cause 4) or return the correct bytes
    def _(a):
        a.li(1, 0x44332211); a.sw(1, 20, 0); a.li(1, 0x88776655); a.sw(1, 20, 4)
        a.lw(2, 20, 1)
    @test('misaligned_lh')
    def _(a):
        a.li(1, 0x44332211); a.sw(1, 20, 0); a.lh(2, 20, 1)
    @test('misaligned_sw')
    def _(a):
        a.li(1, 0x44332211); a.sw(1, 20, 0); a.li(3, 0xAABBCCDD); a.sw(3, 20, 2); a.lw(2, 20, 0); a.lw(4, 20, 4)
    @test('illegal_zero_word')    # class 7
    def _(a):
        a.raw(0); a.addi(5, 0, 1)
    @test('illegal_ones_word')
    def _(a):
        a.raw(0xFFFFFFFF); a.addi(5, 0, 1)
    @test('illegal_unimpl_csr')   # reading a non-existent CSR must trap
    def _(a):
        a.csrr(2, 0x7C0); a.addi(5, 0, 1)
    @test('illegal_load_funct3_3')
    def _(a):
        a.load(3, 2, 20, 0); a.addi(5, 0, 1)
    @test('illegal_slli_funct7')
    def _(a):
        a.raw(0x40001013 | (2 << 7)); a.addi(5, 0, 1)    # SLLI with funct7=0100000 is reserved
    @test('ecall_mcause_mepc')
    def _(a):
        a.ecall(); a.addi(5, 0, 1)
    @test('timer_irq_mcause', irq_at=40)       # class 7: machine timer interrupt is cause 7
    def _(a):
        a.li(1, 0x80); a.csrw(MIE, 1); a.csrrsi(0, MSTATUS, 8)
        a.label('spin'); a.j('spin')
    @test('fence_i_nop')                       # class 7/9: FENCE.I must not trap (no I-cache here)
    def _(a):
        a.fencei(); a.addi(5, 0, 1)
    @test('x0_not_writable')                   # class 11
    def _(a):
        a.addi(0, 0, 5); a.add(2, 0, 0); a.csrrwi(0, MSCR, 3); a.addi(3, 0, 0)
    @test('slt_sltu_sign')
    def _(a):
        a.li(1, -1); a.li(2, 1)
        a.slt(3, 1, 2); a.sltu(4, 1, 2); a.slt(5, 2, 1); a.sltu(6, 2, 1)
        a.raw(0xFFF0A393 & ~0)  # placeholder
    @test('shift_amount_5bit')
    def _(a):
        a.li(1, 1); a.li(2, 33); a.sll(3, 1, 2); a.li(4, 0x80000000); a.sra(5, 4, 2); a.srl(6, 4, 2)
        a.srai(7, 4, 31)
    @test('load_sign_ext')
    def _(a):
        a.li(1, 0x8081F2F3); a.sw(1, 20, 0)
        a.lb(2, 20, 0); a.lbu(3, 20, 0); a.lh(4, 20, 0); a.lhu(5, 20, 0); a.lb(6, 20, 3)
    @test('jalr_clears_bit0')
    def _(a):
        a.li(3, 0x41); a.jalr(1, 3, 0)
        a.org(0x40); a.addi(5, 0, 1); a.hang()
    @test('branch_offset_sign')
    def _(a):
        a.addi(5, 0, 0); a.addi(6, 0, 3); a.label('L'); a.addi(5, 5, 1); a.bne(5, 6, 'L')
        a.li(2, -5); a.li(3, 3); a.blt(2, 3, 'T'); a.addi(7, 0, 99); a.label('T'); a.bltu(3, 2, 'U'); a.addi(8, 0, 99); a.label('U')
    return T

def fix_placeholders(T):
    # replace the two placeholder words (kept above so lambdas stay simple)
    a = T['misaligned_branch_traps'][0]
    a.w = a.w[:-1]
    # branch to pc+6 is not encodable as a taken-branch label; use a raw BEQ x0,x0,+6
    from rv_asm import b_
    a.w[-1] = b_(6, 0, 0, 0)
    a = T['slt_sltu_sign'][0]; a.w = a.w[:-1]

def run(name, a, irq_at, cycles, tmp):
    hx = os.path.join(tmp, name + '.hex')
    open(hx, 'w').write('\n'.join(a.hexlines()) + '\n')
    vvp = os.path.join(tmp, 'sim.vvp')
    src = [os.path.join(RTL, f) for f in ('alu.v','regfile.v','decoder.v','imem.v','dmem.v','gpio.v','uart.v','timer.v','csr.v','brv32_core.v','brv32_mcu.v')] + [os.path.join(HERE, 'tb_audit.v')]
    if not os.path.exists(vvp):
        subprocess.check_call(['iverilog', '-g2012', '-I', RTL, '-o', vvp] + src)
    args = ['vvp', vvp, '+hex=' + hx, '+cycles=%d' % cycles] + (['+irq_at=%d' % irq_at] if irq_at is not None else [])
    out = ''
    if shutil.which('systemd-run'):   # memory-capped scope on a workstation; absent or unusable in CI
        out = subprocess.run(['systemd-run', '--user', '--scope', '-q', '-p', 'MemoryMax=4G'] + args, capture_output=True, text=True).stdout
    if 'PC=' not in out:
        out = subprocess.run(args, capture_output=True, text=True).stdout
    S = {}
    for l in out.splitlines():
        if l.startswith('R') and '=' in l and l[1].isdigit(): k, v = l.split('='); S[k] = int(v, 16) if 'x' not in v else 0xDEADBEEF
        elif l.startswith('D') and '=' in l: k, v = l.split('='); S[k] = int(v, 16)
        elif l.startswith('PC='): S['PC'] = int(l[3:], 16)
        elif l.startswith('MSTATUS='):
            for kv in l.split(): k, v = kv.split('='); S[k] = int(v, 16) if 'x' not in v else 0xDEADBEEF
    return S

# expectation: (predicate, description). PASS == bug absent.
def checks():
    M = 0xFFFFFFFF
    return {
 'csr_zimm_from_rs1_field': (lambda S: S['R2'] == 9 and S['R3'] == 15, 'CSRRWI zimm=9 -> mscratch=9; CSRRSI zimm=6 -> 15'),
 'csr_rs1_rs2_pollution': (lambda S: S['R2'] == 0x1234, 'CSRRW writes rs1 value 0x1234'),
 'mepc_bit1_no_C': (lambda S: S['R2'] == 0x100, 'RV32I without C: mepc[1:0] read as 0 (0x103 -> 0x100)'),
 'mret_returns': (lambda S: S['R5'] == 1 and S['R10'] == 11, 'ecall (cause 11) then mret returns, x5=1'),
 'csr_write_then_mret': (lambda S: S['R5'] == 7, 'csrw mepc,0x40 ; mret -> lands at 0x40 (x5=7)'),
 'mstatus_mpp_after_trap': (lambda S: (S['R13'] >> 11) & 3 == 3, 'mstatus.MPP reads 11 after trap on M-only core'),
 'mstatus_mpp_read': (lambda S: (S['R2'] >> 11) & 3 == 3, 'mstatus.MPP reads 11 after writing 0x1888'),
 'misa_nonzero': (lambda S: S['R2'] == 0x40000100, 'misa = 0x40000100 (RV32 I)'),
 'misaligned_jal_traps': (lambda S: S['R14'] == 1 and S['R10'] == 0 and S['R11'] != 0, 'JAL to pc+6 traps with mcause=0'),
 'misaligned_jalr_traps': (lambda S: S['R14'] == 1 and S['R10'] == 0 and S['R11'] != 0, 'JALR to 0x22 traps cause 0'),
 'misaligned_branch_traps': (lambda S: S['R14'] == 1 and S['R10'] == 0 and S['R11'] != 0, 'taken BEQ to pc+6 traps cause 0'),
 'misaligned_lw': (lambda S: S['R14'] == 1 and S['R10'] == 4 or S['R2'] == 0x55443322, 'LW @+1: trap cause 4 or correct 0x55443322'),
 'misaligned_lh': (lambda S: S['R14'] == 1 and S['R10'] == 4 or S['R2'] == 0x2233, 'LH @+1: trap cause 4 or correct 0x2233'),
 'misaligned_sw': (lambda S: S['R14'] == 1 and S['R10'] == 6 or (S['R2'] == 0xCCDD2211 and S['R4'] == 0x0000AABB), 'SW @+2: trap cause 6 or correct split store'),
 'illegal_zero_word': (lambda S: S['R14'] == 1 and S['R10'] == 2, 'all-zero word: cause 2'),
 'illegal_ones_word': (lambda S: S['R14'] == 1 and S['R10'] == 2, 'all-ones word: cause 2'),
 'illegal_unimpl_csr': (lambda S: S['R14'] == 1 and S['R10'] == 2, 'read of unimplemented CSR 0x7C0 traps cause 2'),
 'illegal_load_funct3_3': (lambda S: S['R14'] == 1 and S['R10'] == 2, 'LOAD funct3=3 reserved -> cause 2'),
 'illegal_slli_funct7': (lambda S: S['R14'] == 1 and S['R10'] == 2, 'SLLI with funct7=0x20 reserved -> cause 2'),
 'ecall_mcause_mepc': (lambda S: S['R14'] == 1 and S['R10'] == 11, 'ecall cause 11'),
 'timer_irq_mcause': (lambda S: S['R14'] == 1 and S['R10'] == 0x80000007, 'machine timer interrupt mcause = 0x80000007'),
 'fence_i_nop': (lambda S: S['R5'] == 1, 'FENCE.I executes as nop'),
 'x0_not_writable': (lambda S: S['R2'] == 0 and S['R3'] == 0, 'x0 stays 0'),
 'slt_sltu_sign': (lambda S: (S['R3'], S['R4'], S['R5'], S['R6']) == (1, 0, 0, 1), 'slt(-1,1)=1 sltu=0 slt(1,-1)=0 sltu=1'),
 'shift_amount_5bit': (lambda S: S['R3'] == 2 and S['R5'] == 0xC0000000 and S['R6'] == 0x40000000 and S['R7'] == M, 'shift by 33 uses 5 bits'),
 'load_sign_ext': (lambda S: (S['R2'], S['R3'], S['R4'], S['R5'], S['R6']) == (0xFFFFFFF3, 0xF3, 0xFFFFF2F3, 0xF2F3, 0xFFFFFF80), 'LB/LBU/LH/LHU extension'),
 'jalr_clears_bit0': (lambda S: S['R5'] == 1, 'JALR 0x41 jumps to 0x40'),
 'branch_offset_sign': (lambda S: S['R5'] == 3 and S['R7'] == 0 and S['R8'] == 0, 'backward branch, BLT/BLTU signs'),
    }

if __name__ == '__main__':
    T = build(); fix_placeholders(T); C = checks(); fails = 0
    only = sys.argv[1:]
    with tempfile.TemporaryDirectory() as tmp:
        for name, (a, irq, cyc) in T.items():
            if only and name not in only: continue
            S = run(name, a, irq, cyc, tmp)
            ok = C[name][0](S)
            fails += (not ok)
            print('%s %-26s %s' % ('PASS' if ok else 'FAIL', name, C[name][1]))
            if not ok or os.environ.get('V'):
                print('     ', {k: '%x' % v for k, v in S.items() if k in ('R2','R3','R4','R5','R6','R7','R8','R10','R11','R12','R13','R14','PC','MSTATUS','MEPC','MCAUSE')})
    sys.exit(1 if fails else 0)
