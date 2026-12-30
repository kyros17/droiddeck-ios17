// x87. A value is kept as a double wherever that holds it exactly. A NaN there means that only the 80-bit form has the value.
constexpr uint32_t kFCW = offsetof(State, FCW);

void Emitter::wide(uint32_t id) { // makes the 80-bit form
    auto it = x87.find(id);
    if (it == x87.end() || it->second.full) return;
    auto &x = it->second;
    x.full = true;
    get(x.d); get(x.d); op(F64Eq);
    op(If); c.u8(0x40);
    get(x.d); call("F80FromD", {F64}, {V128}); set(vals[id].l);
    op(End);
}
uint32_t Emitter::dbl(OrderedNodeWrapper a) { // the double's local
    const uint32_t id = a.ID().Value;
    auto &x = x87[id];
    if (!x.d) {
        x.full = true;
        x.d = local(F64);
        if (vals[id].t != V128) fail("expected an x87 value");
        const auto *o = ir.GetOp<IROp_Header>(a);
        const uint64_t *k = o->Op == OP_LOADNAMEDVECTORCONSTANT ? m.opt.constants(o->C<IROp_LoadNamedVectorConstant>()->Constant) : nullptr;
        if (k) fconst(true, exactDouble(k[0], uint16_t(k[1])));
        else { get(vals[id].l); call("F80ToD", {V128}, {F64}); }
        set(x.d);
    }
    return x.d;
}
void Emitter::both(OrderedNodeWrapper a) { // the double, and the 80-bit form for when it is NaN
    get(dbl(a)); get(vals[a.ID().Value].l);
}
void Emitter::usual() { // 53-bit precision, round to nearest: Windows' own setting
    if (!precise) {
        precise = local(I32);
        f.state(); f.mem(I32Load16U, kFCW); i32(0xf00); op(I32And); i32(0x200); op(I32Eq);
        set(precise);
    }
    get(precise);
}
void Emitter::contextChanged(uint32_t offset, uint32_t size) {
    if (offset < kFCW + 2 && offset + size > kFCW) precise = 0;
}

bool Emitter::x87Ops(Ref node, const IROp_Header *h) {
    const uint32_t id = ir.GetID(node).Value;
    const unsigned size = OpSizeToSize(h->Size);
    const std::string name(GetName(h->Op));
    auto fresh = [&] { // the result
        X87 x;
        x.d = local(F64);
        vals[id] = {V128, local(V128)};
        return x87[id] = x;
    };
    auto slow = [&](const X87 &x) { // the helper's answer is on the stack: a double when the last lane is set
        const uint32_t q = vals[id].l;
        tee(q); lane(33, 0); fconst(true, __builtin_nan("")); get(q); lane(27, 3); op(SelectOp); set(x.d);
    };
    auto isSign = [&](OrderedNodeWrapper a) {
        const auto *o = ir.GetOp<IROp_Header>(a);
        return o->Op == OP_LOADNAMEDVECTORCONSTANT && o->C<IROp_LoadNamedVectorConstant>()->Constant == NamedVectorConstant::NAMED_VECTOR_F80_SIGN_MASK;
    };

    switch (h->Op) {
    case OP_F80CVTTO: {
        const unsigned from = OpSizeToSize(h->C<IROp_F80CVTTo>()->SrcSize);
        const auto src = val(h->Args[0]);
        if (src.t != V128 || (from != 4 && from != 8)) return false;
        auto x = fresh();
        get(src.l); lane(from == 4 ? 31 : 33, 0);
        if (from == 4) op(F64Promote);
        tee(x.d); get(x.d); op(F64Ne);
        op(If); c.u8(0x40);
        f.state(); get(src.l); i32(from); call(name.c_str(), {I32, V128, I32}, {V128}); set(vals[id].l);
        op(End);
        return true;
    }
    case OP_F80ADD: case OP_F80SUB: case OP_F80MUL: case OP_F80DIV: {
        const auto a = h->Args[0], b = h->Args[1];
        const uint32_t da = dbl(a), db = dbl(b);
        const bool sum = h->Op == OP_F80ADD || h->Op == OP_F80SUB;
        usual(); // before the operands, as it may compute
        auto x = fresh();
        get(da); get(db);
        op(h->Op == OP_F80ADD ? F64Add : h->Op == OP_F80SUB ? F64Sub : h->Op == OP_F80MUL ? F64Mul : F64Div);
        tee(x.d);
        if (sum) { op(F64Abs); fconst(true, __builtin_inf()); op(F64Lt); } // a sum below the normal range is exact
        else inRange();
        op(I32And); op(I32Eqz);
        op(If); c.u8(0x40);
        f.state(); both(a); both(b); call((name + "D").c_str(), {I32, F64, V128, F64, V128}, {V128}); slow(x);
        op(End);
        return true;
    }
    case OP_F80SQRT: {
        const uint32_t d = dbl(h->Args[0]);
        usual();
        auto x = fresh();
        get(d); op(F64Sqrt); tee(x.d); inRange(); op(I32And); op(I32Eqz);
        op(If); c.u8(0x40);
        f.state(); both(h->Args[0]); call("F80SQRTD", {I32, F64, V128}, {V128}); slow(x);
        op(End);
        return true;
    }
    case OP_F80ROUND: {
        dbl(h->Args[0]);
        auto x = fresh();
        f.state(); both(h->Args[0]); call("F80RoundD", {I32, F64, V128}, {V128}); slow(x);
        return true;
    }
    case OP_VXOR: case OP_VANDN: { // fchs and fabs
        const auto a = h->Args[0];
        if (size != 16 || !isSign(h->Args[1]) || !x87.contains(a.ID().Value)) return false;
        const uint32_t d = dbl(a), q = vals[a.ID().Value].l;
        auto x = fresh();
        get(d); op(h->Op == OP_VXOR ? F64Neg : F64Abs); tee(x.d); get(x.d); op(F64Ne);
        op(If); c.u8(0x40);
        get(q); get(val(h->Args[1]).l); simd(h->Op == OP_VXOR ? 81 : 79); set(vals[id].l);
        op(End);
        return true;
    }
    case OP_F80CVT: {
        const auto a = h->Args[0];
        const uint32_t d = dbl(a);
        if (size == 4) usual();
        const uint32_t r = local(V128);
        get(d); get(d); op(F64Eq);
        if (size == 4) op(I32And);
        op(If); c.u8(V128);
        v128(0, 0); get(d);
        if (size == 4) { op(F32Demote); lane(32, 0); } else lane(34, 0);
        op(Else);
        f.state(); both(a); i32(size); call("F80CVTD", {I32, F64, V128, I32}, {V128});
        op(End);
        set(r);
        vals[id] = {V128, r};
        return true;
    }
    case OP_F80CVTINT:
        dbl(h->Args[0]);
        f.state(); both(h->Args[0]); i32(size); i32(h->C<IROp_F80CVTInt>()->Truncate); call("F80CVTIntD", {I32, F64, V128, I32, I32}, {I64});
        if (size != 8) op(I32WrapI64);
        def(id, size == 8 ? I64 : I32);
        return true;
    case OP_F80CMP: {
        const auto a = h->Args[0], b = h->Args[1];
        const uint32_t da = dbl(a), db = dbl(b);
        get(da); get(da); op(F64Eq); get(db); get(db); op(F64Eq); op(I32And);
        op(If); c.u8(I32);
        get(da); get(db); op(F64Eq); i32(FCMP_FLAG_EQ); op(I32Shl);
        get(da); get(db); op(F64Lt); i32(FCMP_FLAG_LT); op(I32Shl); op(I32Or);
        op(Else);
        f.state(); both(a); both(b); call("F80CmpD", {I32, F64, V128, F64, V128}, {I32});
        op(End);
        def(id, I32);
        return true;
    }
    default: return false;
    }
}
