import { forwardAPI } from "../../../server/backend";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const proxy = (request: Request) => forwardAPI(request);

export const GET = proxy;
export const HEAD = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
