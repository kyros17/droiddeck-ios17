// Guest memory, FEX's context and locked operations.
bool Emitter::memoryOps(Ref node, const IROp_Header *h) {
    const uint32_t id = ir.GetID(node).Value;
    const unsigned size = OpSizeToSize(h->Size);
    const uint8_t gt = size == 8 ? I64 : I32;
    auto isFpr = [](RegClass c) { return c == RegClass::FPR; };
    auto type = [&](bool fpr) { return fpr ? V128 : gt; };
    auto held32 = [&] { return held(I32); };

    switch (h->Op) {
    // Context.
    case OP_LOADCONTEXT: {
        auto o = h->C<IROp_LoadContext>();
        f.state(); load(size, isFpr(o->Class), o->Offset); def(id, type(isFpr(o->Class)));
        return true;
    }
    case OP_LOADCONTEXTPAIR: {
        auto o = h->C<IROp_LoadContextPair>();
        const bool v = isFpr(o->Class);
        f.state(); load(size, v, o->Offset); def(o->OutValue1, type(v));
        f.state(); load(size, v, o->Offset + size); def(o->OutValue2, type(v));
        return true;
    }
    case OP_STORECONTEXT: case OP_STORECONTEXTPAIR: {
        auto put = [&](OrderedNodeWrapper a, uint32_t offset) {
            Val v = val(a);
            f.state();
            if (v.t == V128) {
                get(v.l);
                if (size == 10) { raw(8, true, offset); f.state(); get(v.l); smem(89, offset + 8); c.u8(4); return; }
            } else push(v, size == 8);
            raw(size, v.t == V128, offset);
        };
        if (h->Op == OP_STORECONTEXT) { auto o = h->C<IROp_StoreContext>(); put(o->Value, o->Offset); }
        else { auto o = h->C<IROp_StoreContextPair>(); put(o->Value1, o->Offset); put(o->Value2, o->Offset + size); }
        contextChanged(h->Op == OP_STORECONTEXT ? h->C<IROp_StoreContext>()->Offset : h->C<IROp_StoreContextPair>()->Offset, 2 * size);
        return true;
    }
    case OP_LOADCONTEXTINDEXED: {
        auto o = h->C<IROp_LoadContextIndexed>();
        f.state(); g32(o->Index); i32(o->Stride); op(I32Mul); op(I32Add);
        load(size, isFpr(o->Class), o->BaseOffset); def(id, type(isFpr(o->Class)));
        return true;
    }
    case OP_FORMCONTEXTADDRESS: {
        auto o = h->C<IROp_FormContextAddress>();
        f.state(); g32(o->Index); i32(o->Stride); op(I32Mul); op(I32Add); def(id, I32);
        return true;
    }
    case OP_STORECONTEXTINDEXED: {
        auto o = h->C<IROp_StoreContextIndexed>();
        Val v = val(o->Value);
        f.state(); g32(o->Index); i32(o->Stride); op(I32Mul); op(I32Add);
        auto a = held32();
        get(a); if (v.t == V128) get(v.l); else push(v, size == 8);
        if (size == 10) { raw(8, true, o->BaseOffset); get(a); get(v.l); smem(89, o->BaseOffset + 8); c.u8(4); }
        else raw(size, v.t == V128, o->BaseOffset);
        return true;
    }
    case OP_CONTEXTCLEAR: {
        auto o = h->C<IROp_ContextClear>();
        contextChanged(o->Offset, o->Size);
        f.state(); i32(o->Offset); op(I32Add); i32(0); i32(o->Size); c.u8(0xfc); c.uleb(11); c.u8(0);
        return true;
    }
    case OP_LOADDF: // 1 or -1
        f.state(); f.mem(I64Load8S, offsetof(State, flags) + FEXCore::X86State::RFLAG_DF_RAW_LOC); def(id, I64);
        return true;
    // Loads and stores.
    case OP_LOADMEM: case OP_LOADMEMTSO: {
        auto o = h->C<IROp_LoadMem>(); // both have the same operands
        address(o->Addr, o->Offset, o->OffsetType, o->OffsetScale);
        load(size, isFpr(o->Class)); def(id, type(isFpr(o->Class)));
        if (h->Op == OP_LOADMEMTSO) fence();
        return true;
    }
    case OP_STOREMEM: case OP_STOREMEMTSO: {
        auto o = h->C<IROp_StoreMem>();
        if (h->Op == OP_STOREMEMTSO) fence();
        address(o->Addr, o->Offset, o->OffsetType, o->OffsetScale);
        store(size, val(o->Value), 0, toState(o->Addr));
        return true;
    }
    case OP_LOADMEMPAIR: {
        auto o = h->C<IROp_LoadMemPair>();
        const bool v = isFpr(o->Class);
        g32(o->Addr); if (o->Offset) { i32(o->Offset); op(I32Add); }
        auto a = held32();
        get(a); load(size, v); def(o->OutValue1, type(v));
        get(a); load(size, v, size); def(o->OutValue2, type(v));
        return true;
    }
    case OP_STOREMEMPAIR: {
        auto o = h->C<IROp_StoreMemPair>();
        g32(o->Addr); if (o->Offset) { i32(o->Offset); op(I32Add); }
        auto a = held32();
        get(a); store(size, val(o->Value1), 0, toState(o->Addr));
        get(a); store(size, val(o->Value2), size, toState(o->Addr));
        return true;
    }
    case OP_LOADMEMX87SVEOPTPREDICATE: g32(h->C<IROp_LoadMemX87SVEOptPredicate>()->Addr); load(10, true); def(id, V128); return true;
    case OP_STOREMEMX87SVEOPTPREDICATE: {
        auto o = h->C<IROp_StoreMemX87SVEOptPredicate>();
        g32(o->Addr); store(10, val(o->Value), 0, toState(o->Addr));
        return true;
    }
    case OP_VSTORENONTEMPORAL: {
        auto o = h->C<IROp_VStoreNonTemporal>();
        g32(o->Addr); i32(int32_t(o->Offset)); op(I32Add); store(size, val(o->Value));
        return true;
    }
    case OP_VSTORENONTEMPORALPAIR: {
        auto o = h->C<IROp_VStoreNonTemporalPair>();
        g32(o->Addr); i32(int32_t(o->Offset)); op(I32Add);
        auto a = held32();
        get(a); store(size, val(o->ValueLow));
        get(a); store(size, val(o->ValueHigh), size);
        return true;
    }
    case OP_VLOADNONTEMPORAL: {
        auto o = h->C<IROp_VLoadNonTemporal>();
        g32(o->Addr); i32(int32_t(o->Offset)); op(I32Add); load(size, true); def(id, V128);
        return true;
    }
    case OP_VLOADVECTORELEMENT: {
        auto o = h->C<IROp_VLoadVectorElement>();
        const unsigned es = OpSizeToSize(h->ElementSize);
        g32(o->Addr);
        if (es == 16) { load(16, true); def(id, V128); return true; }
        vec(o->DstSrc); smem(84 + e(es)); c.u8(o->Index); done(node, size);
        return true;
    }
    case OP_VSTOREVECTORELEMENT: {
        auto o = h->C<IROp_VStoreVectorElement>();
        const unsigned es = OpSizeToSize(h->ElementSize);
        g32(o->Addr);
        if (es == 16) { store(16, val(o->Value)); return true; }
        auto a = held32();
        check(a, 0, es);
        get(a); vec(o->Value); smem(88 + e(es)); c.u8(o->Index);
        return true;
    }
    case OP_VBROADCASTFROMMEM: {
        const unsigned es = OpSizeToSize(h->ElementSize);
        g32(h->Args[0]); smem(es == 16 ? 0 : 7 + e(es)); done(node, size);
        return true;
    }
    // The stack.
    case OP_PUSH: {
        auto o = h->C<IROp_Push>();
        const unsigned n = OpSizeToSize(o->ValueSize);
        Val v = val(o->Value);
        g(o->Addr, size == 8); imm(size == 8, n); op(size == 8 ? I64Sub : I32Sub);
        auto to = held(gt);
        get(to); if (size == 8) op(I32WrapI64);
        store(n, v);
        vals[id] = {gt, to};
        return true;
    }
    case OP_PUSHTWO: return false; // made by register allocation only
    case OP_POP: {
        auto o = h->C<IROp_Pop>();
        const unsigned n = OpSizeToSize(o->Size);
        g32(o->InoutAddr); load(n, false); def(o->OutValue, n == 8 ? I64 : I32);
        g(o->InoutAddr, is64); imm(is64, n); op(is64 ? I64Add : I32Add); assign(o->InoutAddr, is64 ? I64 : I32);
        return true;
    }
    // Repeated string operations run in a helper, which also reports the pages it changes.
    case OP_MEMSET: {
        auto o = h->C<IROp_MemSet>();
        const unsigned n = OpSizeToSize(o->Size);
        g32(o->Addr); if (!o->Prefix.IsInvalid()) { g32(o->Prefix); op(I32Add); }
        g64(o->Value); g32(o->Length); i32(n); g32(o->Direction); call("stos", {I32, I64, I32, I32, I32}, {});
        g(o->Addr, is64); g(o->Length, is64); g(o->Direction, is64); imm(is64, n);
        op(is64 ? I64Mul : I32Mul); op(is64 ? I64Mul : I32Mul); op(is64 ? I64Add : I32Add); def(id, is64 ? I64 : I32);
        return true;
    }
    case OP_MEMCPY: {
        auto o = h->C<IROp_MemCpy>();
        const unsigned n = OpSizeToSize(o->Size);
        g32(o->Dest); g32(o->Src); g32(o->Length); i32(n); g32(o->Direction); call("movs", {I32, I32, I32, I32, I32}, {});
        auto advance = [&](OrderedNodeWrapper from, OrderedNodeWrapper to) {
            g(from, is64); g(o->Length, is64); g(o->Direction, is64); imm(is64, n);
            op(is64 ? I64Mul : I32Mul); op(is64 ? I64Mul : I32Mul); op(is64 ? I64Add : I32Add); def(to, is64 ? I64 : I32);
        };
        advance(o->Dest, o->OutDstAddress);
        advance(o->Src, o->OutSrcAddress);
        return true;
    }
    case OP_CACHELINECLEAR: return true;
    case OP_CACHELINEZERO: {
        g32(h->Args[0]); i32(~63u); op(I32And);
        auto a = held32();
        for (int i = 0; i < 4; i++) {
            v128(0, 0);
            Val zero{V128, held(V128)};
            get(a); store(16, zero, i * 16);
        }
        return true;
    }
    // Locked operations. The kinds match helpers.cpp.
    case OP_CAS: { auto o = h->C<IROp_CAS>(); rmw(node, h, 0x48, 0, o->Addr, {val(o->Expected), val(o->Desired)}); return true; }
    case OP_ATOMICSWAP: rmw(node, h, 0x41, 1, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHADD: rmw(node, h, 0x1e, 2, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHSUB: rmw(node, h, 0x25, 3, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHAND: rmw(node, h, 0x2c, 4, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHOR: rmw(node, h, 0x33, 5, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHXOR: rmw(node, h, 0x3a, 6, h->Args[1], {val(h->Args[0])}); return true;
    case OP_ATOMICFETCHCLR: {
        g(h->Args[0], size == 8); imm(size == 8, ~0ull); op(size == 8 ? I64Xor : I32Xor);
        Val inverted{gt, held(gt)};
        rmw(node, h, 0x2c, 4, h->Args[1], {inverted});
        return true;
    }
    case OP_ATOMICFETCHNEG: {
        g32(h->Args[0]);
        auto a = held32();
        check(a, 0, size);
        get(a); i64(0); i64(0); i32(7); i32(size); call("unaligned", {I32, I64, I64, I32, I32}, {I64});
        if (size != 8) op(I32WrapI64);
        def(id, gt);
        return true;
    }
    case OP_CASPAIR: {
        auto o = h->C<IROp_CASPair>();
        const bool wide = OpSizeToSize(h->ElementSize) == 8;
        g32(o->Addr);
        auto a = held32();
        check(a, 0, wide ? 16 : 8);
        if (wide) {
            f.state(); get(a); g64(o->ExpectedLo); g64(o->ExpectedHi); g64(o->DesiredLo); g64(o->DesiredHi);
            call("cas16", {I32, I32, I64, I64, I64, I64}, {});
            f.state(); f.mem(I64Load, EXTRA(scratch)); def(o->OutLo, I64);
            f.state(); f.mem(I64Load, EXTRA(scratch) + 8); def(o->OutHi, I64);
            return true;
        }
        auto join = [&](OrderedNodeWrapper lo, OrderedNodeWrapper hi) {
            g32(lo); op(I64ExtendI32U); g32(hi); op(I64ExtendI32U); i64(32); op(I64Shl); op(I64Or);
            return held(I64);
        };
        auto expected = join(o->ExpectedLo, o->ExpectedHi), desired = join(o->DesiredLo, o->DesiredHi);
        get(a); get(expected); get(desired); i32(0); i32(8); call("unaligned", {I32, I64, I64, I32, I32}, {I64});
        auto old = held(I64);
        get(old); op(I32WrapI64); def(o->OutLo, I32);
        get(old); i64(32); op(I64ShrU); op(I32WrapI64); def(o->OutHi, I32);
        return true;
    }
    default: return false;
    }
}
