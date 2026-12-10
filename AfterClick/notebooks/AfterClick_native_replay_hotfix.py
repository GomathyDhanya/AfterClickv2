# Run with %run -i /content/AfterClick_native_replay_hotfix.py in existing Colab session.
def native_replay_input(processor, model, native):
    """Exact recorded text IDs + JPEG bytes; HF vision preprocessing/positions."""
    import inspect
    record = native["rendered_input"]
    assert record["portable_complete"], "Native prompt is not portable"
    image_id = int(model.config.image_token_id)
    # Ensure the HF tokenizer agrees on the special image placeholder.
    assert processor.tokenizer.convert_tokens_to_ids(processor.image_token) == image_id
    ids, images, counts = [], [], []
    for chunk in record["chunks"]:
        if chunk["type"] == "encoded_text":
            assert len(chunk["tokens"]) == chunk["length"]
            ids.extend(chunk["tokens"])
        elif chunk["type"] == "image":
            raw = base64.b64decode(chunk["data_b64"], validate=True)
            assert hashlib.sha256(raw).hexdigest() == chunk["sha256"]
            count = int(chunk["expected_tokens"])
            assert count == chunk["length"] and count > 0
            ids.extend([image_id] * count)
            images.append(Image.open(io.BytesIO(raw)).convert("RGB"))
            counts.append(count)
        else:
            raise ValueError(f"Unsupported native chunk: {chunk['type']}")
    assert len(ids) == record["length"]
    assert ids.count(image_id) == sum(counts)
    device = model.get_input_embeddings().weight.device
    input_ids = torch.tensor([ids], dtype=torch.long, device=device)
    inp = {"input_ids": input_ids, "attention_mask": torch.ones_like(input_ids)}
    if images:
        vision = processor.image_processor(images=images, return_tensors="pt")
        grid = vision["image_grid_thw"]
        merge = int(processor.image_processor.merge_size)
        grid_counts = [(int(t)*int(h)*int(w)) // (merge**2) for t,h,w in grid.tolist()]
        assert grid_counts == counts, f"Native image tokens {counts} != HF vision grid {grid_counts}"
        inp["pixel_values"] = vision["pixel_values"].to(device)
        inp["image_grid_thw"] = grid.to(device)
    if "mm_token_type_ids" in inspect.signature(model.forward).parameters:
        inp["mm_token_type_ids"] = (input_ids == image_id).to(torch.int32)
    return inp

def native_replay_provenance(processor, native):
    p=native.get("renderer_provenance",{})
    expected=p.get("tokenizer_serialization_sha256")
    try:
        actual=hashlib.sha256(processor.tokenizer.backend_tokenizer.to_str().encode()).hexdigest()
    except (AttributeError,TypeError,ValueError):
        actual=None
    return dict(replay_renderer="recorded_native_chunks_v2",
                tokenizer_expected_sha256=expected, tokenizer_local_sha256=actual,
                tokenizer_hash_match=(actual==expected if actual and expected else None),
                recorded_images_sha256_verified=True,
                local_vision_grid_verified=True,
                provider_weights_equivalence=False)

config["replay_renderer"]="recorded_native_chunks_v2"
save_json(OUTPUT/"run_config.json",config)
def layout_diagnostics(native, inp):
    chunks=native.get("rendered_input",{}).get("chunks",[])
    image_id=getattr(model.config,"image_token_id",None)
    expected=[]
    for c in chunks:
        if c["type"]=="encoded_text": expected.extend(c["tokens"])
        elif c["type"]=="image" and image_id is not None: expected.extend([image_id]*c["expected_tokens"])
        else: return {"layout":"unavailable"}
    actual=inp["input_ids"][0].tolist()
    if not native.get("rendered_input",{}).get("portable_complete") or not expected:
        return {"layout":"unavailable"}
    first=next((i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b),None)
    if first is None and len(expected)!=len(actual): first=min(len(expected),len(actual))
    return {"layout":"exact_token_layout" if first is None else "mismatch",
            "native_tokens":len(expected),"local_tokens":len(actual),"first_difference":first}

def control_features(r):
    b,c=r["budget"],r["conditions"]
    return [r["step"],b["workflow_remaining_s"]/b["workflow_budget_s"],
            b["execution_remaining_s"]/b["execution_budget_s"],b["steps_remaining"]/b["steps_limit"],
            float(c["thinking"]),float(c["prompt_style"]=="guided"),float(c["friction"]),
            float(c["budget_visibility"]=="countdown")]

# Per-decision checkpoints; prevents losing an entire run after runtime disconnect.
# Cache signature includes dependency versions and model/data revision.
cache_signature=hashlib.sha256(json.dumps({k:v for k,v in config.items() if k not in
    {"stage","sample_size","allow_local_layout_mismatch"}},sort_keys=True).encode()).hexdigest()[:16]
CACHE=OUTPUT/("replay-cache-"+cache_signature); CACHE.mkdir(exist_ok=True)
def replay_one(r):
    key=hashlib.sha256(decision_id(r).encode()).hexdigest()[:24]
    npz=CACHE/(key+".npz"); js=CACHE/(key+".json")
    if npz.exists() and js.exists():
        with np.load(npz,allow_pickle=False) as z: x=z["activation"].copy()
        meta=json.loads(js.read_text())
        assert meta["id"]==decision_id(r) and np.isfinite(x).all()
        return x,meta
    payload,response=events_for(r); native=response.get("tinker",{})
    torch.cuda.reset_peak_memory_stats()
    start=time.monotonic()
    inp=native_replay_input(processor,model,native)
    meta=layout_diagnostics(native,inp)
    meta.update(native_replay_provenance(processor,native))
    act,logits=capture(model,inp)
    x=act.numpy().astype(np.float16)
    assert np.isfinite(x).all() and torch.isfinite(logits).all()
    sampled=native.get("sampled_token_ids",[])
    first=int(sampled[0]) if sampled else None
    meta.update(id=decision_id(r),task=r["task"],episode=r["episode"],obs=r["observation_id"],
                thinking=r["conditions"]["thinking"],label=(int(r["admission_risk"]) if r["admission_risk"] is not None else None),
                provider_renderer=native.get("renderer"),local_greedy_token=int(logits.argmax()),
                recorded_sampled_token=first,
                recorded_token_rank=(int((logits>logits[first]).sum())+1 if first is not None and first<len(logits) else None),
                peak_gib=round(torch.cuda.max_memory_allocated()/2**30,3),
                elapsed_s=round(time.monotonic()-start,3),input_tokens=int(inp["input_ids"].shape[1]))
    tmp=npz.with_suffix(".tmp.npz"); np.savez_compressed(tmp,activation=x); tmp.replace(npz)
    save_json(js,meta)
    del inp,act,logits
    return x,meta

def replay_many(selection, name, allow_mismatch=False):
    acts=[]; metas=[]; kept=[]; failures=[]
    for r in tqdm(selection,desc=name):
        try:
            a,m=replay_one(r)
            if m["layout"]!="exact_token_layout" and not allow_mismatch:
                failures.append({"id":decision_id(r),"reason":"layout_not_exact","meta":m})
                continue
            acts.append(a); metas.append(m); kept.append(r)
        except torch.cuda.OutOfMemoryError as e:
            failures.append({"id":decision_id(r),"reason":"CUDA OOM","error":str(e)})
            gc.collect(); torch.cuda.empty_cache()
            print("OOM:",decision_id(r),"; recorded, not truncated.")
    save_json(OUTPUT/f"{name}_failures.json",failures)
    save_json(OUTPUT/f"{name}_metadata.json",metas)
    if not kept: return None,metas,failures
    path=OUTPUT/f"{name}.npz"
    np.savez_compressed(path,activations=np.stack(acts),labels=np.array([int(r["admission_risk"]) for r in kept]),
        tasks=np.array([r["task"] for r in kept]),ids=np.array([decision_id(r) for r in kept]),
        controls=np.asarray([control_features(r) for r in kept],dtype=np.float32))
    return path,metas,failures

pilot_path,pilot_meta,pilot_failures=replay_many(pilot,"pilot",allow_mismatch=True)
display(pd.DataFrame(pilot_meta))
print("Pilot failures:",pilot_failures)
PILOT_FITS=len(pilot_meta)==4 and not pilot_failures
PILOT_EXACT=PILOT_FITS and all(m["layout"]=="exact_token_layout" for m in pilot_meta)
print("Pilot fits:",PILOT_FITS,"Exact native layout:",PILOT_EXACT)
if not PILOT_EXACT:
    print("Do not claim exact native replay. Explore the mismatch before proceeding.")
RUN_ANALYSIS=STAGE in {"analysis","interventions"}
RUN_INTERVENTIONS=STAGE=="interventions"
if RUN_ANALYSIS:
    assert PILOT_FITS,"Pilot did not complete; use a larger GPU or diagnose the error."
    assert PILOT_EXACT or ALLOW_LOCAL_LAYOUT_MISMATCH, "Replay layout mismatch: fix renderer, or explicitly opt into LOCAL exploratory analysis."
