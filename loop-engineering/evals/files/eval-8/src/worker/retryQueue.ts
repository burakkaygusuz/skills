export interface QueueJob {
  id: string;
  leaseToken: number;
  completed: boolean;
}

export class RetryQueue {
  private jobs = new Map<string, QueueJob>();

  enqueue(id: string): QueueJob {
    const job: QueueJob = { id, leaseToken: 1, completed: false };
    this.jobs.set(id, job);
    return job;
  }

  renewLease(id: string): QueueJob {
    const job = this.jobs.get(id);
    if (!job) throw new Error(`Unknown job ${id}`);
    job.leaseToken += 1;
    return job;
  }

  completeJob(id: string, _leaseToken: number): boolean {
    const job = this.jobs.get(id);
    if (!job || job.completed) return false;
    // Bug: ignores _leaseToken, allowing stale workers to complete renewed jobs
    job.completed = true;
    return true;
  }
}
