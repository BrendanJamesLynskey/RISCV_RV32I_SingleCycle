#!/usr/bin/env python3
"""Tiny RV32I assembler used by the audit tests (labels, fixups, hex output)."""

M32 = 0xFFFFFFFF

def r_(f7, rs2, rs1, f3, rd, op): return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def i_(imm, rs1, f3, rd, op): return ((imm & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def s_(imm, rs2, rs1, f3, op=0x23):
    return (((imm >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((imm & 0x1F) << 7) | op
def b_(imm, rs2, rs1, f3):
    return (((imm >> 12) & 1) << 31) | (((imm >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (((imm >> 1) & 0xF) << 8) | (((imm >> 11) & 1) << 7) | 0x63
def j_(imm, rd):
    return (((imm >> 20) & 1) << 31) | (((imm >> 1) & 0x3FF) << 21) | (((imm >> 11) & 1) << 20) | (((imm >> 12) & 0xFF) << 12) | (rd << 7) | 0x6F

class Asm:
    def __init__(self): self.w = []; self.lab = {}; self.fix = []
    def pc(self): return 4 * len(self.w)
    def label(self, n): self.lab[n] = self.pc()
    def org(self, addr):
        while self.pc() < addr: self.w.append(0x13)
    def raw(self, x): self.w.append(x & M32)
    def addi(self, rd, rs1, imm): self.raw(i_(imm, rs1, 0, rd, 0x13))
    def li(self, rd, v):
        v &= M32
        hi = (v + 0x800) >> 12 & 0xFFFFF
        lo = v - (hi << 12)
        lo = ((lo + 0x800) & 0xFFF) - 0x800
        if hi: self.raw((hi << 12) | (rd << 7) | 0x37); self.addi(rd, rd, lo)
        else: self.addi(rd, 0, lo)
    def op(self, f7, f3, rd, rs1, rs2): self.raw(r_(f7, rs2, rs1, f3, rd, 0x33))
    def add(s, rd, a, b): s.op(0, 0, rd, a, b)
    def sub(s, rd, a, b): s.op(0x20, 0, rd, a, b)
    def sll(s, rd, a, b): s.op(0, 1, rd, a, b)
    def slt(s, rd, a, b): s.op(0, 2, rd, a, b)
    def sltu(s, rd, a, b): s.op(0, 3, rd, a, b)
    def srl(s, rd, a, b): s.op(0, 5, rd, a, b)
    def sra(s, rd, a, b): s.op(0x20, 5, rd, a, b)
    def slli(s, rd, a, sh): s.raw(i_(sh, a, 1, rd, 0x13))
    def srai(s, rd, a, sh): s.raw(i_(sh | 0x400, a, 5, rd, 0x13))
    def sw(s, rs2, rs1, off): s.raw(s_(off, rs2, rs1, 2))
    def sh(s, rs2, rs1, off): s.raw(s_(off, rs2, rs1, 1))
    def sb(s, rs2, rs1, off): s.raw(s_(off, rs2, rs1, 0))
    def load(s, f3, rd, rs1, off): s.raw(i_(off, rs1, f3, rd, 0x03))
    def lw(s, rd, rs1, off): s.load(2, rd, rs1, off)
    def lh(s, rd, rs1, off): s.load(1, rd, rs1, off)
    def lhu(s, rd, rs1, off): s.load(5, rd, rs1, off)
    def lb(s, rd, rs1, off): s.load(0, rd, rs1, off)
    def lbu(s, rd, rs1, off): s.load(4, rd, rs1, off)
    def csrrw(s, rd, csr, rs1): s.raw(i_(csr, rs1, 1, rd, 0x73))
    def csrrs(s, rd, csr, rs1): s.raw(i_(csr, rs1, 2, rd, 0x73))
    def csrrc(s, rd, csr, rs1): s.raw(i_(csr, rs1, 3, rd, 0x73))
    def csrrwi(s, rd, csr, z): s.raw(i_(csr, z, 5, rd, 0x73))
    def csrrsi(s, rd, csr, z): s.raw(i_(csr, z, 6, rd, 0x73))
    def csrrci(s, rd, csr, z): s.raw(i_(csr, z, 7, rd, 0x73))
    def csrr(s, rd, csr): s.csrrs(rd, csr, 0)
    def csrw(s, csr, rs1): s.csrrw(0, csr, rs1)
    def ecall(s): s.raw(0x73)
    def ebreak(s): s.raw(0x00100073)
    def mret(s): s.raw(0x30200073)
    def fencei(s): s.raw(0x0000100F)
    def jalr(s, rd, rs1, off): s.raw(i_(off, rs1, 0, rd, 0x67))
    def jal_imm(s, rd, imm): s.raw(j_(imm, rd))
    def jal(s, rd, name): s.fix.append((len(s.w), 'j', rd, name)); s.w.append(0)
    def br(s, f3, a, b, name): s.fix.append((len(s.w), 'b', (f3, a, b), name)); s.w.append(0)
    def beq(s, a, b, n): s.br(0, a, b, n)
    def bne(s, a, b, n): s.br(1, a, b, n)
    def blt(s, a, b, n): s.br(4, a, b, n)
    def bltu(s, a, b, n): s.br(6, a, b, n)
    def j(s, n): s.jal(0, n)
    def hang(s): s.jal_imm(0, 0)
    def hexlines(s):
        for idx, kind, arg, name in s.fix:
            off = s.lab[name] - 4 * idx
            s.w[idx] = j_(off, arg) if kind == 'j' else b_(off, arg[2], arg[1], arg[0])
        return ["%08x" % (x & M32) for x in s.w]
